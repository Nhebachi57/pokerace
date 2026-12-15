#!/usr/bin/env python3
"""PokeRace relay: shares each player's overworld position with the others in the same room.

Games connect over TCP and speak JSON, one object per line (see docs/multiplayer.md):

    game -> server   {"t":"hello","v":1,"room":"RACE1","name":"SACHA","game":"CPUE","key":"...","build":1793900000}
                     {"t":"state","map":3,"x":172,"y":0,"z":826,"fx":...,"dir":1,...}
    server -> game   {"t":"welcome","id":1,"room":"RACE1","max":4}
                     {"t":"peer","id":2,"name":"OLGA","game":"CPUE","colour":1,"map":3,...}
                     {"t":"left","id":2}
                     {"t":"wheel","i":2,"secs":13,"slots":"1:107:BONUS +1000 ARGENT|0:36:MALUS GELE 30 S|..."}
                     {"t":"outdated","msg":"..."}   (its build is older than the newest one seen)
                     {"t":"error","msg":"..."}

A wheel's slots are "bonus:share:label" (share in thousandths of the wheel); `i` is the one it
stops on, after `secs` (0: at once, the organiser clicked it). Its effect follows as usual.

Players open the HTTP port in a browser: /joueur is their page, /admin the organiser's, /state the rooms as JSON.
Only the standard library is used, so `python3 pokerace/server.py` is all it takes.

On the internet, give it a password (POKERACE_PASSWORD, or --password) and the players the same
one in their pokerace.cfg: without it anyone who finds the port can join a room.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
import calendar
import dataclasses
import functools
import hmac
import json
import os
import re
import time
import traceback
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import random

import camps
import duels
import effects as fx
import eggs
import episodes
import friends
import games
import icons
import keep
import organiser
import palpad
import playtime
import race as race_mod
import rules as rules_mod
import strategy
import terrain
import tms as tms_mod
import townmap
import underway
from race import Race, RaceError

# Each pair's map headers (games.Family.maps, in web/: readable names, and which are towns and
# routes, made from the decompilations' names). Event tiles go in the chunks of the towns and routes.
WEB_DIR = Path(__file__).with_name("web")


@functools.lru_cache(maxsize=None)
def walkable_maps(maps: str | None) -> frozenset:
    if not maps:
        return frozenset()
    try:
        kinds = json.loads((WEB_DIR / maps).read_text(encoding="utf-8"))["kinds"]
    except (OSError, ValueError, KeyError):
        return frozenset()
    return frozenset(i for i, k in enumerate(kinds) if k in ("route", "town"))


def overlay_text(text: str) -> str:
    """Words for the games' overlay (mp_net.cpp, FontText), whose font has capitals and no accents."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


# The room's log, the organiser's journal (/journal): the whole race, kept with the room.
LOG_LENGTH = 3000
SPINS_KEPT = 40  # (the wheel's last spins, for the pages)
# The pause's recap in the games (Hub._recap_for, the mutator's "recap"): the episode's log lines that
# matter, told by their mark (deaths, missed catches, Pokemon back, runs started again, the
# Soul-Link's falls; the duels won) and the players' bilans; this many lines at most, and all of them
# short enough for the games' line (frontend/mp_net.cpp, MaxLine).
DUEL_BACK_SECONDS = 2  # a duellist back on the field from the Club: the pause holds their game this long after, its fade-in over
# A battle's result from the Club this soon after its duel started is the duel before's, from the
# other duellist's game, late (Hub.club_report): the Club's connection alone takes longer.
DUEL_SHORTEST_SECONDS = 30
RECAP_MARKS, RECAP_LINES, RECAP_CHARS = ("💀", "💔", "💖", "🔄", "🔗"), 14, 2400
# Each player's own journal on their page (Room.note): the log's lines by them, naming them or about
# every player, this many at most, kept for as long as the room. The page gets theirs alone.
HISTORY_LENGTH = 1000
# The Soul-Link's leash (rules "leash"): checked this often while an episode runs; past it, the more
# advanced teammate frozen this long, again and again until the other comes; a word from this share.
LEASH_CHECK_SECONDS = 5
LEASH_FREEZE_SECONDS = 6
LEASH_WARN = 0.8
# A Soul-Link pair split between a party and a box: the episode's seconds the teammates have to put
# it right before both are told (Hub._unpaired).
UNPAIRED_SECONDS = 60
EVERYONE = episodes.EVERYONE  # (who a log line is about when it is about every player: Room.note)
ICON_COUNT = 8  # the players' icons on the map (web/map.js, PLAYER_ICONS)
COLOUR_COUNT = 4  # the players' colours, on the pages and in the games (web/map.js PLAYER_COLOURS, multiplayer.h Colours)
# How long the wheels turn on the race pages and in the games: the length of their sound
# (web/sounds/wheel.mp3, the organiser's own, never in the repository). The game gets its effects
# when they stop. (At an episode's end every player's wheel turns at once.)
WHEEL_SECONDS = 13
# The organiser's odds for the wheels, kept beside the relay across restarts.
ODDS_FILE = Path(__file__).with_name("wheel_odds.json")
# The organiser's mutator for each room code, kept the same way (rules.py).
RULES_FILE = Path(__file__).with_name("room_rules.json")
# The rooms as they stand (their race, the players' inventories, deaths, log...), written every few
# seconds, until the organiser finishes their game (Hub.saved).
ROOMS_FILE = Path(__file__).with_name("rooms.json")
ROOMS_SAVE_SECONDS = 5
SOUND_FILE = Path(__file__).with_name("web") / "sounds" / "wheel.mp3"

# The official map behind the race page: an image the organiser sends (their own, kept beside the
# relay and never in the repository), one per game (the code's first three letters), and how the
# game's tiles fall on it (pixel = a * tile + b, found from two towns the organiser clicks).
OFFICIAL_DIR = Path(__file__).with_name("web") / "maps"
MAX_MAP_IMAGE = 8 * 1024 * 1024
IMAGE_TYPES = {"png": (b"\x89PNG", "image/png"), "jpg": (b"\xff\xd8\xff", "image/jpeg"), "webp": (b"RIFF", "image/webp")}
GAME3_RE = re.compile(r"^[A-Z0-9]{3}$")


MAX_GRID = 64  # maps across and down (Platinum's grid is 30 by 30, HeartGold's 47 by 17)


def check_grid(msg: dict) -> dict:
    """A game's outdoors grid of maps ({"w", "h", "cells": each map's header ID}), checked."""
    w, h, cells = msg.get("w"), msg.get("h"), msg.get("cells")
    if not (isinstance(w, int) and isinstance(h, int) and 1 <= w <= MAX_GRID and 1 <= h <= MAX_GRID and isinstance(cells, list)
            and len(cells) == w * h and all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 0xFFFF for c in cells)):
        raise ProtocolError("bad map")
    return {"w": w, "h": h, "cells": cells}


def official_maps() -> dict:
    try:
        data = json.loads((OFFICIAL_DIR / "calibration.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def shown_maps(directory: Path = OFFICIAL_DIR) -> dict:
    """The map behind the race pages for each game: the game's own Town Map from the ROM, placed by
    itself (townmap.py), unless the organiser chose their own image ("use": "image"). `own`: they
    have one; `rom_ready`: the Town Map is there to use instead."""
    maps = official_maps()
    for drawn in directory.glob("*.rom.png"):
        game3, own = drawn.name[:3], maps.get(drawn.name[:3], {})
        if own.get("use") == "image":
            maps[game3] = {**own, "rom_ready": True}
        else:
            maps[game3] = {"image": drawn.name, "v": int(drawn.stat().st_mtime), **townmap.CALIBRATIONS.get(game3, townmap.CALIBRATION),
                           **drawn_places(drawn), "rom": True, "own": bool(own.get("image"))}
    return maps


def drawn_places(drawn: Path) -> dict:
    """What a game's Town Map adds to its calibration, kept beside it (Black 2's zones: townmap.zones)."""
    try:
        data = json.loads(drawn.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def draw_town_maps(roms: terrain.Library, directory: Path = OFFICIAL_DIR) -> list:
    """Each of the organiser's ROMs' Town Map, kept as <GAME>.rom.png beside their own images."""
    done = []
    for code, rom in sorted(roms.roms.items()):
        key = terrain.base_key(code)  # (one map for a pair: HeartGold's is SoulSilver's; a hack's, its game's)
        if key not in townmap.GAMES or key in done:
            continue
        try:
            data, lines = townmap.render(rom), townmap.zones(rom)
            directory.mkdir(exist_ok=True)
            (directory / f"{key}.rom.png").write_bytes(data)
            if lines:
                (directory / f"{key}.rom.json").write_text(json.dumps({"zones": lines}), encoding="utf-8")
            done.append(key)
        except (OSError, terrain.RomError) as e:
            print(f"[pokerace] {rom.name}: no Town Map ({e})", flush=True)
    return done


def save_official(game3: str, entry: dict) -> None:
    maps = official_maps()
    maps[game3] = {**maps.get(game3, {}), **entry}
    OFFICIAL_DIR.mkdir(exist_ok=True)
    tmp = OFFICIAL_DIR / "calibration.json.new"
    tmp.write_text(json.dumps(maps), encoding="utf-8")
    tmp.replace(OFFICIAL_DIR / "calibration.json")

PROTOCOL_VERSION = 1
MAX_LINE = 8192              # bytes; a longer line closes the connection (the games' map grid is the longest)
MAX_ROOMS = 32
RACE_SYNC_SECONDS = 5.0      # how often the games are told the time left (they count down in between)
TRAIL_SECONDS = 5.0          # how often an episode's timelapse takes the players' places (Hub._trail)
PING_SECONDS = 2.0           # how often the relay times each game there and back (Hub._pings)
MAX_PING_MS = 30000          # a slower answer is not counted (a game stuck, or a pong of a session before)
MAX_HTTP_BODY = 4096
REVIVE_WINDOW = 60.0         # seconds a used revive may bring a Nuzlocke's dead Pokemon back (Hub.revived)
MAX_PLAYERS_PER_ROOM = 4     # a PokeRace is four trainers (two against two at most)
MAX_CONNECTIONS = 64
MAX_MESSAGES_PER_SECOND = 40 # a game sends about 15; more are dropped
HELLO_TIMEOUT = 10.0         # seconds to say hello before being dropped
MAX_BAD_PASSWORDS = 5        # wrong passwords from one address before it waits
BAD_PASSWORD_WINDOW = 60.0   # seconds: the wrong ones counted, and the wait

ROOM_RE = re.compile(r"^[A-Z0-9]{3,12}$")
NAME_RE = re.compile(r"^[A-Z0-9 _\-]{1,12}$")
GAME_RE = re.compile(r"^[A-Z0-9]{4}$")
# The pages' view of a game no one plays (Hub.preview): its room, whose code ROOM_RE refuses (so
# nothing the pages send acts on it), and its one player, the visitor.
PREVIEW_ROOM, PREVIEW_PLAYER = "APERÇU", "TOI"

# The state fields a game may send, with their allowed range. Anything else is ignored.
INT32 = (-(2**31), 2**31 - 1)
STATE_FIELDS = {
    "map": (0, 65535),
    "x": (-32768, 32767),
    "y": (-32768, 32767),
    "z": (-32768, 32767),
    "fx": INT32,  # the position in the game's own fixed point (1 tile = 16 * 4096)
    "fy": INT32,
    "fz": INT32,
    "dir": (0, 3),      # up, down, left, right
    "ms": (0, 2**31 - 1),  # when the game took it, by its own clock: the others draw it walk on that time
    "gender": (0, 1),
    "mode": (0, 15),    # walking, cycling, surfing...
    "field": (0, 1),    # 1 while the overworld is up (0 in a battle or a menu)
    "mx": (0, 65535),   # the map matrix: 0 is the outdoors (one grid for all of it), others indoors
    "badges": (0, games.BADGES),  # the badges won (HeartGold, SoulSilver: Johto's and Kanto's), for the wheel's prizes
    "money": (0, 999999),  # for the bets, bounties and bids (strategy.py)
    "playtime": (0, 999 * 3600 + 3599),  # the save's play time in seconds, against the race's (playtime.py)
    "league": (0, 1),  # the Hall of Fame entered (the Champion beaten): the finish line
    "tp": (0, 1),      # 1 where the game would let the player fly away: the wheel's Teleport malus may come
    "progress": (0, 100),  # how far the story is, 100 the Hall of Fame: the wheel leans on the gaps (Hub._gap)
    "dex": (0, games.SPECIES),  # the Pokedex's species seen (the bingo's, strategy.py)
    # The party's first Pokemon, who follows its player in HeartGold and SoulSilver (the others' games
    # draw it): its species, then bit 11 shiny, 12 female, 13 to 17 its form; 0 none (an egg, fainted).
    "lead": (0, 2**18 - 1),
}
# A party Pokemon: species (up to the fifth generation's), level, hp, max hp, status (the low byte: sleep's
# turns, then poison, burn, freeze, paralysis, toxic), egg, and from newer games its personality
# and where it was met (for the rules: rules.py).
PARTY_FIELDS = ((1, games.SPECIES), (1, 100), (0, 999), (1, 999), (0, 255), (0, 1), (0, 0xFFFFFFFF), (0, 0xFFFF), (0, 1))


class ProtocolError(Exception):
    """A message that breaks the protocol: the connection is closed with its text."""


def parse_line(raw: bytes) -> dict:
    if len(raw) > MAX_LINE:
        raise ProtocolError("line too long")
    try:
        msg = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProtocolError("not JSON")
    if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
        raise ProtocolError("not a message")
    return msg


def clean_name(value) -> str:
    """Player names are shown with the game's overlay font: capitals, digits, a few signs."""
    if not isinstance(value, str):
        raise ProtocolError("bad name")
    name = value.strip().upper()
    if not NAME_RE.match(name):
        raise ProtocolError("bad name")
    return name


def check_hello(msg: dict) -> tuple[str, str, str]:
    if msg.get("v") != PROTOCOL_VERSION:
        raise ProtocolError("protocol version %d needed" % PROTOCOL_VERSION)
    room = msg.get("room")
    game = msg.get("game")
    if not isinstance(room, str) or not ROOM_RE.match(room.upper()):
        raise ProtocolError("bad room code")
    if not isinstance(game, str) or not GAME_RE.match(game):
        raise ProtocolError("bad game code")
    return room.upper(), clean_name(msg.get("name")), game


OUTDATED = {"t": "outdated", "msg": "JEU ANCIEN : DEMANDE LA MISE A JOUR"}  # (the game's font: no accents)


def check_build(msg: dict) -> int:
    """The game's version from its hello (the time of its newest source file, tools/pc/build_all.sh);
    0: a game of before, or one built otherwise, which says none."""
    build = msg.get("build", 0)
    if not isinstance(build, int) or isinstance(build, bool) or not 0 <= build < 2**40:
        raise ProtocolError("bad build")
    return build


def check_state(msg: dict) -> dict:
    state = {}
    for key, (lo, hi) in STATE_FIELDS.items():
        if key not in msg:
            continue
        value = msg[key]
        # (bool is an int in Python; true/false are not positions.)
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            raise ProtocolError("bad %s" % key)
        state[key] = value
    return state


def check_encounter(msg: dict) -> dict:
    """A wild battle's Pokemon as a game says it (the Nuzlocke's first-encounter rule)."""
    fields = {"pid": (0, 0xFFFFFFFF), "species": (1, games.SPECIES), "map": (0, 65535), "shiny": (0, 1), "roamer": (0, 1), "balls": (0, 1)}
    out = {}
    for key, (lo, hi) in fields.items():
        value = msg.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            raise ProtocolError("bad encounter")
        out[key] = value
    out["fish"] = int(msg.get("fish") == 1)  # (a rod brought it: the bingo's; none from a game of before)
    out["rolled"] = int(msg.get("rolled") == 1)  # (the grass's, not a script's: no static clause; 0 from a game of before)
    return out


def check_battle(msg: dict) -> dict:
    """A battle over, as a game says it for the bingo (frontend/multiplayer.h, FollowBattle): a
    trainer's or a wild one, won, a Pokemon of the party hurt, the first one hurt, an item used, the
    Balls thrown."""
    fields = {"trainer": (0, 1), "won": (0, 1), "hurt": (0, 1), "lead": (0, 1), "item": (0, 1), "balls": (0, 99)}
    out = {}
    for key, (lo, hi) in fields.items():
        value = msg.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            raise ProtocolError("bad battle")
        out[key] = value
    return out


def check_club(msg: dict) -> dict:
    """What a game saw in the Wi-Fi Club (frontend/mp_give.h): {"refused": 1}, its player's "no" to
    the connection, or {"won": 0|1}, a battle there over."""
    for key, allowed in (("refused", (1,)), ("won", (0, 1))):
        value = msg.get(key)
        if key in msg and isinstance(value, int) and not isinstance(value, bool) and value in allowed:
            return {key: value}
    raise ProtocolError("bad club")


def check_caps(msg: dict) -> set:
    """The wheel's effects a game says it can do: {"t": "caps", "kinds": [...]}."""
    kinds = msg.get("kinds")
    if not isinstance(kinds, list) or len(kinds) > 64 or not all(isinstance(k, str) and 0 < len(k) <= 16 for k in kinds):
        raise ProtocolError("bad caps")
    return set(kinds)


def check_species(msg: dict) -> int | None:
    """The highest national number a game has, when it says (its caps' "species": a Black 2 hack
    with the later generations' Pokemon, frontend/basegame.h); None: its pair's Pokedex."""
    n = msg.get("species")
    if n is None:
        return None
    if type(n) is not int or not 1 <= n <= games.SPECIES:
        raise ProtocolError("bad caps")
    return n


def check_has(msg: dict) -> set | None:
    """What a game can do beyond the wheel's effects (its caps' "has": games.FEATURES), or None
    from a game of before, which goes as its pair's build does (games.Family.has)."""
    has = msg.get("has")
    if has is None:
        return None
    if not isinstance(has, list) or len(has) > 32 or not all(isinstance(h, str) and 0 < len(h) <= 16 for h in has):
        raise ProtocolError("bad caps")
    return set(has) & games.FEATURES


def check_music(msg: dict) -> dict:
    """A game's music settings, as it says them or as a player's page asks for them: "normal" (1:
    at normal speed while the game runs faster), "off" (1: no music) and "volume" (0 to 100):
    main.cpp's FAST FORWARD MUSIC and MUSIC VOLUME."""
    music = {k: msg.get(k) for k in ("normal", "off", "volume")}
    if not all(type(v) is int for v in music.values()) or music["normal"] not in (0, 1) or music["off"] not in (0, 1) \
            or not 0 <= music["volume"] <= 100:
        raise ProtocolError("bad music")
    return music


def check_song(msg: dict, before: dict | None) -> dict:
    """The music a game says it plays now (music_mirror.h, Now), for the player's page: "song", its
    name in the ROM's sound archive ("" none), "state" ("playing", "paused" by the game, "none"),
    "system_mute" (1: Windows' volume mixer has the game muted, win_mixer.h) and "since", when the
    song started by the relay's clock. Nothing from a game of before."""
    if "song" not in msg and "state" not in msg:
        return {}
    song, state, mute = msg.get("song"), msg.get("state"), msg.get("system_mute", 0)
    if type(song) is not str or not re.fullmatch(r"[A-Za-z0-9_]{0,48}", song) or state not in ("playing", "paused", "none") \
            or type(mute) is not int or mute not in (0, 1):
        raise ProtocolError("bad music")
    since = before["since"] if before and before.get("song") == song else time.monotonic()
    return {"song": song, "state": state, "system_mute": mute, "since": since}


def same_game(a: str, b: str) -> bool:
    """Games that race together: the same pair of versions in any language (CPUE and CPUF,
    HeartGold and SoulSilver, Black and White, Black 2 and White 2: games.py)."""
    return games.same(a, b)


@dataclass
class Player:
    id: int
    name: str
    game: str
    room: str
    state: dict = field(default_factory=dict)
    updated: float = 0.0
    outdoor: tuple | None = None  # the last tile outdoors (matrix 0), where the race page shows them indoors
    party: list = field(default_factory=list)  # [species, level, hp, max hp, status, egg] each, as the game sent it
    shown: set = field(default_factory=set)    # the players this one's game is drawing (rules.sees)
    caps: set | None = None  # the wheel's effects their game can do, as it said ("caps"; None: a game of before)
    has: set | None = None   # what else their game can do (check_has; None: as its pair's build, games.py)
    species: int | None = None  # the highest species their game has, if it said (a Black 2 hack's: check_species)
    catch_here: bool | None = None  # whether a catch is possible where they are, as their game was last told
    redo_at: float = 0.0  # when the battle of a Soul-Link zone's first encounter is judged (hub clock: Strategy._redo_ends)
    revive_times: list = field(default_factory=list)  # when their game said each of the wheel's revives used, not yet bringing one back (Hub.revived)
    compass: str | None = None  # the compass last sent to their game (Hub._compass)
    now: str | None = None      # what is under way, as last sent to their game (underway.messages)
    ping: int | None = None     # their game's time there and back, in ms, as last timed (Hub.pong; None: not yet)
    build: int = 0  # their game's version, as its hello said (check_build; 0: not said)
    music: dict | None = None  # their game's music settings, as it last said them (check_music; None: a game of before)
    over_told: bool = False  # their game told GAME OVER on this connection (camps.py)
    tms: list = field(default_factory=list)  # their ROM's TM01-95 moves, as their game said ("tms": tms.py; empty: not said)
    address: str = ""  # where their game connects from (its IP): a page there signs in as them only (RelayServer._here)

    def peer_message(self, room: Room) -> dict:
        return {"t": "peer", "id": self.id, "name": self.name, "game": self.game, "colour": room.colours.get(self.name, 0), **self.state}


@dataclass
class Pending:
    """A wheel's effects on their way to a player's game."""
    due: float          # on the hub's clock
    room: str
    player: str
    effects: list
    note: str           # for the room's log, once they are given
    wheel: dict         # the wheel as the player's game draws it (_wheel_message)


@dataclass
class Room:
    code: str
    game: str | None  # the first player's game (None for a room the organiser made first)
    race: Race
    players: dict = field(default_factory=dict)  # id -> Player
    events: fx.Events = field(default_factory=fx.Events)
    matrix: dict | None = None   # the outdoors' grid of maps, as a game sent it: {"w", "h", "cells"}
    log: list = field(default_factory=list)    # what happened, newest last (for the race page)
    spins: list = field(default_factory=list)  # the wheel's results, newest last
    history: dict = field(default_factory=dict)  # player name -> their own lines of the log, newest last (Room.note)
    icons: dict = field(default_factory=dict)  # player name -> their icon on the map (web/map.js)
    colours: dict = field(default_factory=dict)  # player name -> their colour for this race (Hub._give_colour)
    friend_keys: dict = field(default_factory=dict)  # player name -> their game's friend code (palpad.friend_key)
    rules: dict = field(default_factory=lambda: rules_mod.check(rules_mod.DEFAULT))  # the organiser's mutator
    tracker: rules_mod.Tracker = field(default_factory=rules_mod.Tracker)  # the players' Pokemon, for the rules
    vision: dict = field(default_factory=dict)  # player name -> {"scout" or "blind": until, on Race.elapsed}
    shields: set = field(default_factory=set)   # the players whose next malus is blocked
    mirrors: set = field(default_factory=set)   # the players whose next malus goes back (the Mirror)
    maluses: list = field(default_factory=list)  # the lasting maluses sent, for the organiser to take back (Hub.stop)
    timed: list = field(default_factory=list)    # the timed effects sent, for a game that comes back (underway.resume)
    plays: strategy.Plays = field(default_factory=strategy.Plays)  # the player pages' strategy (strategy.py)
    duels: list = field(default_factory=list)   # the wheel's duels to start or to settle (duels.Duel)
    leaving: dict = field(default_factory=dict)  # duellist -> when back on the field (None: still in the Club), their duel at the pause over: played on till then (_back_from_duels)
    duel_ep: int | None = None  # the episode a duel was drawn in: one an episode at most (Hub._useless)
    recap_lines: list = field(default_factory=list)  # [episode, text]: the log's lines for the pause's recap (RECAP_MARKS)
    trail: list = field(default_factory=list)  # [episode, its second, [[name, x, z]...]]: the episode's timelapse (Hub._trail)
    watch: playtime.Watch = field(default_factory=playtime.Watch)  # play outside the race (the mutator's locks)
    run: int = 0  # this race's number: a game's auto-save is this race's only (multiplayer.h); new at each reset
    league: dict = field(default_factory=dict)  # player name -> the Hall of Fame flag their game last sent
    finish: list = field(default_factory=list)  # those who reached it in the race, in order: {"name", "ep", "at"}
    marks: dict = field(default_factory=dict)   # player name -> (badges, best level, deaths) at the episode's start
    over: dict = field(default_factory=dict)    # player name -> True in GAME OVER, False lifted by the organiser (camps.py)
    empty_since: float | None = None  # when its last player left (hub clock): the strategy's times wait for their return
    # The episode's random events (episodes.Episodes): those on ({"id", "effect"}), the episode they are
    # for, the super-events (Mad, Bipolar), the episode's draws, those drawn in this race, the played
    # time of the Mad episode's next change and of the next repeat.
    event_list: list = field(default_factory=list)
    event_ep: int = 0
    event_mad: bool = False
    event_bipolar: bool = False
    event_draws: int = 0
    event_seen: set = field(default_factory=set)
    event_change: float = 0.0
    event_next: float = 0.0
    event_refresh: float = 0.0
    leash: dict = field(default_factory=dict)  # a Soul-Link team ("A", "B") -> "ok", "warn" or "far", as last told
    away: dict = field(default_factory=dict)   # player name -> the team they left on going (Hub._team_away), theirs again on their return
    leash_checked: float = 0.0                 # the hub clock when the leash was last looked at
    unpaired: dict = field(default_factory=dict)       # a split Soul-Link pair (player, pid, mate, mate's pid) -> the race's time it was first seen
    unpaired_told: dict = field(default_factory=dict)  # those told, still split -> Tracker.unpaired's entry (the pages show it)

    def note(self, player: str, text: str, kind: str = "info", about: str = "", everyone: bool = False) -> None:
        """A line in the room's log (`about`: what an effect does, in a sentence: effects.explained),
        in the journal of its player, of those it names and, `everyone` (an arrival, an auction), of all."""
        entry = {"at": round(time.time(), 1), "player": player, "text": text, "kind": kind, "ep": self.race.episode,
                 **({"about": about} if about else {})}
        self.log.append(entry)
        del self.log[:-LOG_LENGTH]
        if kind == "recap" or text.startswith(RECAP_MARKS) or (text.startswith("⚔") and " bat " in text):
            ep = self.race.episode  # (an episode's end and its pause: still its number)
            line = "Bilan de %s :%s" % (player, text.split(":", 1)[-1]) if kind == "recap" else text  # (whose, in the games)
            self.recap_lines = [r for r in self.recap_lines if r[0] >= ep - 1][-4 * RECAP_LINES:] + [[ep, line]]
        names = {p.name for p in self.players.values()} | {n for team in self.rules.get("teams", {}).values() for n in team}
        for name in names if player == EVERYONE or everyone else {n for n in names if n in text} | ({player} - {""}):
            lines = self.history.setdefault(name, [])
            lines.append(entry)
            del lines[:-HISTORY_LENGTH]


# A room's parts the relay's file does not keep as they are: who is connected, the race and the
# play times (Hub.saved); and the classes in what it keeps (keep.py).
ROOM_NOT_KEPT = ("players", "race", "watch")
KEPT_CLASSES = {c.__name__: c for c in (fx.Events, fx.EventTile, rules_mod.Tracker, rules_mod.Mon, strategy.Plays,
                                        duels.Duel, playtime.Played)}


class Hub(strategy.Strategy, episodes.Episodes, camps.Camps, eggs.Eggs):
    """The rooms and who is in them (the player pages' strategy from strategy.Strategy). It does no I/O: each call returns the messages to send,
    as (player id, message) pairs, so it can be tested on its own."""

    def __init__(self, max_players: int = MAX_PLAYERS_PER_ROOM, minutes: float = race_mod.DEFAULT_MINUTES,
                 clock=time.monotonic, rng: random.Random | None = None, walkable: set | None = None,
                 roms: terrain.Library | None = None, grids: Path | None = None):
        self.rooms: dict[str, Room] = {}
        # Where each game's outdoors grid is kept, as a game sent it (None: nowhere), so that a room
        # has its map, its calibration and its tiles before anyone goes outside.
        self.grids = grids
        self.max_players = max_players
        self.minutes = minutes
        self.clock = clock
        self.rng = rng or random.SystemRandom()
        self.walkable = walkable  # (a test's towns and routes, for every pair; None: each pair's own)
        self.roms = roms or terrain.Library()
        self.odds = fx.default_odds()
        self.tile_odds = fx.default_odds()  # (the event tiles' surprises: the wheel's slots, their own weights)
        self.mission_odds = fx.default_mission_odds()  # (a mission's prize: the wheel's bonuses, their own weights)
        self.bingo_tries: dict = {}  # (room code, player) -> the clock when no bingo grid could be drawn for them (strategy.py)
        self.rares: dict = {}  # each pair's rare Pokemon the organiser chose (none: games.default_rares), rares_of
        # The organiser's mutator by room code, for a room made again with that code (after a
        # restart: RelayServer.load_rules, or once its players all left before the race).
        self.saved_rules: dict[str, dict] = {}
        self.pending: list[Pending] = []  # the wheels' effects, until the wheels stop
        self._next_id = 1
        self.newest_build = 0  # the newest game version seen since the start: the organiser's (check_build)
        self._next_effect = 1
        self._next_duel = 1
        self.duel_since: dict = {}  # (room code, duel id) -> the clock as the duel started (club_report)
        self._last_sync = self._last_tick = self._last_ping = clock()
        self._quiet: set = set()  # the effects whose doing is not for the room's log (the Nuzlocke's words in battle)
        # The relay's PC's local time, as seconds counted as if it were UTC: the games' DS clock
        # with the mutator's same time for all (rules.py).
        self.wall = lambda: calendar.timegm(time.localtime())

    def _effects(self, player: Player, effect: dict) -> list:
        """An effect for a player, as what to send to the games (the label stays here: a game shows
        `hud`). Some are the relay's own, and their player's game only says so: who sees whom (for
        an episode's played time), the shield (a malus that comes next is blocked), and those that
        reach the player's rivals (effects.RIVALS), the Mirror (the next malus sent back, once),
        Double or nothing (the wheel again), and the player page's strategy (strategy.py)."""
        room, kind = self.rooms[player.room], effect.get("kind")
        effect = self._capped(room, effect)
        if "src" not in effect and effect.get("by") not in (None, player.name):  # (who sent it: the game's third line)
            effect = {**effect, "src": overlay_text("DE LA PART DE " + effect["by"])}
        if effect.get("bonus") is False and player.name in room.mirrors and not effect.get("mirrored"):
            room.mirrors.discard(player.name)
            back = self._mirrored_to(room, player, effect.get("by"))
            room.note(player.name, "🪞 Miroir : « %s » renvoyé à %s" % (effect.get("label", "malus"), back.name if back else "personne"), "wheel")
            out = self._effects(player, {"kind": "note", "hud": "BONUS : MIROIR, MALUS RENVOYE", "src": effect.get("src", "")})
            return out + (self._effects(back, {**effect, "mirrored": True, "src": overlay_text("RENVOYE PAR LE MIROIR DE " + player.name)})
                          if back else [])
        if effect.get("bonus") is False and player.name in room.shields:
            room.shields.discard(player.name)
            room.note(player.name, "🛡 Bouclier : « %s » bloqué" % effect.get("label", "malus"), "wheel")
            return self._effects(player, {"kind": "note", "hud": "BONUS : BOUCLIER, MALUS BLOQUE", "src": effect.get("src", "")})
        kept = self._keep(room, player, effect)  # (a bonus for later, in the inventory: strategy.py)
        if kept is not None:
            return kept
        if kind == "item" and effect.get("item") in fx.REVIVE_ITEMS:  # (what bounds the revives its game may say used)
            room.tracker.given[player.name] = room.tracker.given.get(player.name, 0) + max(effect.get("count", 0), 0)
        out = self._bounty_hit(room, player.name, effect.get("cause", effect.get("by"))) if effect.get("bonus") is False else []
        malus = effect.get("label", kind) if effect.get("bonus") is False and "event" not in effect else None
        if kind in rules_mod.VISION:
            room.vision.setdefault(player.name, {})[kind] = room.race.elapsed() + room.race.duration
        elif kind == "shield":
            room.shields.add(player.name)
        elif kind == "mirror":
            room.mirrors.add(player.name)
        elif kind == "double":
            out += self.wheel(room.code, player.name, double=True, src="DOUBLE OU RIEN")[1]
        elif kind == "shiny" and not effect.get("linked") and room.rules["mode"] in rules_mod.SOULLINK and room.rules["format"] == "2v2":
            # (The Soul-Link: the linked teammate's next wild Pokemon shiny too.)
            mate = next((p for p in room.players.values() if p.name == rules_mod.teammate(room.rules, player.name)), None)
            if mate is not None:
                key = "shiny%d" % room.plays.next_id  # (the two shinies of this spin: linked, Hub._spun_shiny)
                room.plays.next_id += 1
                for name in (player.name, mate.name):
                    room.tracker.wheel.setdefault(name, []).append(key)
                room.note(mate.name, "✨ Lien d'âme : %s a aussi le bonus Shiny de %s" % (mate.name, player.name), "wheel")
                out += self._effects(mate, {**effect, "linked": True, "hud": "BONUS SHINY : LIEN D AME", "hint": "SHINY GRACE A " + player.name,
                                            "src": "SOUL-LINK"})
        elif kind == "item" and effect.get("item") in fx.REVIVE_ITEMS and effect.get("count", 0) > 0 and not effect.get("linked") \
                and room.rules["mode"] in rules_mod.SOULLINK and room.rules["format"] == "2v2":
            # (The Soul-Link: the linked teammate a Rappel Max too, for the Pokemon linked to the one
            # it brings back: the two choose the pair together, on their pages' Liens Soul-Link.)
            mate = next((p for p in room.players.values() if p.name == rules_mod.teammate(room.rules, player.name)), None)
            if mate is not None:
                room.note(mate.name, "💖 Lien d'âme : %s reçoit aussi un Rappel Max de %s : choisissez ensemble la paire à ranimer "
                          "(page Joueur, Liens Soul-Link)" % (mate.name, player.name), "wheel")
                out += self._effects(mate, {**effect, "linked": True, "hud": "BONUS RAPPEL MAX : LIEN D AME",
                                            "hint": "RAPPEL MAX GRACE A " + player.name, "src": "SOUL-LINK",
                                            "info": player.name + " a gagné un Rappel Max : toi aussi, pour ranimer ton Pokémon lié "
                                                    "au sien. Choisissez ensemble la paire (page Joueur, Liens Soul-Link)."})
        elif kind == "egg":
            return out + self._lay_eggs(room, player, effect)  # (its words to the game: eggs.py)
        elif kind == "potato":
            self._potato_to(room, player)
        elif kind == "chests":
            self._chests_for(room, player)
        elif kind == "auction":
            out += self._open_auction(room, player)
        elif kind == "duel":
            room.duels.append(duels.Duel(self._next_duel, player.name))
            room.duel_ep = room.race.episode
            self._next_duel += 1
            room.note(player.name, "⚔ Duel : %s choisit qui il défie" % player.name, "wheel")
        elif kind in fx.RIVALS:
            rivals = [p for p in room.players.values() if p is not player and rules_mod.teammate(room.rules, player.name) != p.name]
            if kind == "steal":
                # From the rival furthest ahead (badges, then the levels of the team).
                level = lambda p: (p.state.get("badges", 0), sum(m[1] for m in p.party if not m[5]))
                rivals = sorted(rivals, key=level)[-1:]
            for rival in rivals:
                out += self._effects(rival, {**fx.on_rival(effect, player.name), "by": player.name, "src": overlay_text("ROUE DE " + player.name)})
            if kind == "steal":
                return out + self._effects(player, {"kind": "money", "amount": effect["amount"], "hud": effect["hud"]})
        if kind in rules_mod.VISION or kind in ("shield", "duel", "mirror", "double", "potato", "chests", "auction") or kind in fx.RIVALS:
            effect = {"kind": "note", "hud": effect["hud"], **({"src": effect["src"]} if effect.get("src") else {})}
        if kind == "speed":
            room.watch.speed(player.name, effect.get("factor", 1), effect.get("secs", 0) * room.rules["speed"])
        if kind == "night" and "event" not in effect:  # (a random event's night: its own length, episodes.py)
            effect = {**effect, "secs": round(room.race.duration)}  # (one episode of play: the game counts it down)
        if kind == "money":
            self._mission_money(room, player, effect.get("amount", 0))
        msg = {"t": "effect", "id": self._next_effect,
               **{k: v for k, v in effect.items() if k not in ("label", "bonus", "info", "by", "mirrored", "linked", "cause")}}
        if isinstance(effect.get("factor"), (int, float)):
            msg["pct"] = round(effect["factor"] * 100)  # (the games read whole numbers only: x1.3 is 130)
        if kind == "rare" or (kind == "wildspecies" and effect.get("mode") == "rare"):
            # (The player's game's rare Pokemon, between | signs: a game of before keeps its own.)
            msg["rares"] = "|".join(map(str, self.rares_of(games.family_key(player.game))))
        self._next_effect += 1
        if malus is not None and (kind in rules_mod.VISION or msg.get("secs")):
            self._lasting(room, player, kind, malus, msg)
        if msg.get("secs", 0) > 1 and "event" not in msg:  # (an event's come again on their own: _event_send)
            underway.remember(room, player.name, msg)
        return out + [(player.id, msg)]

    @staticmethod
    def _lasting(room: Room, player: Player, kind: str, label: str, msg: dict) -> None:
        """A malus that lasts, for the organiser's page: whose, what, until when (on the race's played
        time, as the games count it), and what to send again to stop it (Hub.stop)."""
        now = room.race.elapsed()
        secs = room.race.duration if kind in rules_mod.VISION else msg["secs"]
        room.maluses = [m for m in room.maluses if m["until"] > now] + [{
            "id": msg["id"], "player": player.name, "kind": kind, "label": label, "until": now + secs,
            "stop": {k: v for k, v in msg.items() if k not in ("t", "id", "hud", "hint")}}]

    def stop(self, room_code, body: dict) -> list:
        """The organiser takes back an event under way ({"event": id}: episodes.stop_event) or a
        player's lasting malus ({"malus": id}): sent again to their game for 1 second, the shortest a
        game keeps one (who sees whom is the relay's own). Returns what to send."""
        room = self._existing(room_code)
        if "event" in body:
            return self.stop_event(room, body["event"])
        found = next((m for m in room.maluses if m["id"] == body.get("malus") and m["until"] > room.race.elapsed()), None)
        if found is None:
            raise RaceError("no such malus under way")
        room.maluses.remove(found)
        room.timed = [t for t in room.timed if t["id"] != found["id"]]  # (not again for a game that comes back)
        room.note(found["player"], "🧹 Malus retiré par l'organisation : %s (%s)" % (found["label"], found["player"]), "wheel")
        if found["kind"] in rules_mod.VISION:
            room.vision.get(found["player"], {}).pop(found["kind"], None)
            return []
        player = next((p for p in room.players.values() if p.name == found["player"]), None)
        if player is None:
            return []  # (away: their game keeps it until it runs out)
        msg = {"t": "effect", "id": self._next_effect, **found["stop"], "secs": 1, "hud": ""}
        self._next_effect += 1
        return [(player.id, msg)]

    def _mirrored_to(self, room: Room, player: Player, by) -> Player | None:
        """Where the Mirror sends a malus back: to the rival who sent it if they are still here,
        else to one of the player's rivals at random (None: nobody to send it to)."""
        mate = rules_mod.teammate(room.rules, player.name)
        rivals = [p for p in room.players.values() if p is not player and p.name != mate]
        sender = [p for p in rivals if p.name == by]
        return sender[0] if sender else (self.rng.choice(rivals) if rivals else None)

    def _player(self, room: Room, name) -> Player:
        if not isinstance(name, str):
            raise RaceError("bad player")
        found = [p for p in room.players.values() if p.name == name.strip().upper()]
        if not found:
            raise RaceError("no such player in the room")
        return found[0]

    def _existing(self, room_code) -> Room:
        if not isinstance(room_code, str) or room_code.upper() not in self.rooms:
            raise RaceError("no such room")
        return self.rooms[room_code.upper()]

    def wheel(self, room_code, name, double: bool = False, src: str = "ROUE DE FIN D EPISODE") -> tuple[dict, list]:
        """The end-of-episode wheel for one player: a bonus or a malus, its prize after their badges.
        It reaches the game (and the room's log) once the wheel has stopped on the race pages,
        WHEEL_SECONDS later. Turning again for Double or nothing (`double`): not on that slot again,
        a bonus doubled, a malus called off."""
        room = self._existing(room_code)
        player = self._player(room, name)
        badges = player.state.get("badges")
        odds = self._odds(room, player)
        if double:
            again = [0 if fx.effect(i, None)["kind"] == "double" else w for i, w in enumerate(odds)]
            odds = again if any(again) else odds
        index = fx.spin(self.rng, odds)
        effect = self._prize(index, player)
        cancelled = double and not effect["bonus"]
        if cancelled:
            effect = {"kind": "note", "hud": "DOUBLE OU RIEN : MALUS ANNULE", "label": effect["label"] + " (annulé : double ou rien)",
                      "bonus": False, "info": "Double ou rien : ce malus est annulé."}
        elif double:
            effect = self._capped(room, fx.doubled(effect))
        spin = {"at": round(time.time(), 1), "player": player.name, "label": effect["label"], "bonus": effect["bonus"], "info": effect.get("info", ""),
                "i": index, "badges": badges, "tier": fx.tier(badges, games.badges(player.game)), "episode": room.race.episode,
                "secs": WHEEL_SECONDS, "odds": odds, **({"double": True} if double else {})}
        # (A malus called off is no malus: no shield or mirror for it.)
        effects = [{**effect, "bonus": None, "src": src} if cancelled else {**effect, "src": src}]  # (src: why it turned, for the game)
        game = self._wheel_message(odds, index, player)
        if self._joker_may_save(room, player.name, effects):
            # (Their Joker can turn it again from their page: their game says so as it turns, and
            # the pages' click does not stop it, Hub.wheel_stop.)
            spin["joker"] = game["joker"] = 1
        room.spins.append(spin)
        del room.spins[:-SPINS_KEPT]
        self.pending.append(Pending(self.clock() + WHEEL_SECONDS, room.code, player.name, effects,
                                    ("Double ou rien : " if double else "Roue : ") + effect["label"], game))
        return spin, [(player.id, game)]

    def _wheel_message(self, odds: list, index: int, player: Player) -> dict:
        """The wheel for the player's own game (frontend/multiplayer.h draws it): its slices with a
        chance, each "bonus:share:label" (in thousandths of the wheel, the label in the overlay's
        font: the prize's hud), and the one it stops on."""
        shown = sorted((i for i, w in enumerate(odds) if w > 0), key=lambda i: not fx.SLOTS[i][0])  # (bonuses first, as the pages)
        total = sum(odds[i] for i in shown)
        slots = "|".join("%d:%d:%s" % (fx.SLOTS[i][0], max(1, round(odds[i] * 1000 / total)), self._prize(i, player)["hud"])
                         for i in shown)
        return {"t": "wheel", "i": shown.index(index), "secs": WHEEL_SECONDS, "slots": slots}

    def wheel_stop(self, room_code, name) -> list:
        """A turning wheel stopped by the organiser's click (web/wheel.js): its effects now rather
        than when it would have stopped, the player's game showing it stopped too, and the pages."""
        room = self._existing(room_code)
        player = self._player(room, name)
        mine = [p for p in self.pending if p.room == room.code and p.player == player.name]
        if not mine:
            raise RaceError("no wheel turning for this player")
        # (A wheel their Joker could still save turns to its end: the time to play it.)
        mine = [p for p in mine if not self._joker_may_save(room, player.name, p.effects)]
        if not mine:
            raise RaceError("a Joker may still turn this wheel again")
        for p in mine:
            p.due = 0
        spin = next((s for s in reversed(room.spins) if s["player"] == player.name), None)
        if spin is not None:
            spin["stopped"] = True
        return [(player.id, {**p.wheel, "secs": 0}) for p in mine] + self._deliver(self.clock())

    @staticmethod
    def _rules_off(room: Room) -> set:
        """The slots a room's rules leave with nothing to do: who sees whom when everyone does, a
        teammate made invisible with no teammates."""
        off = set(rules_mod.VISION) if room.rules["visibility"] != "teams" else set()
        if room.rules["format"] != "2v2":
            off.add("blind")
        if room.rules["mode"] not in rules_mod.NUZLOCKE:
            off.add("second")  # (the Deuxième chance: a Nuzlocke's catch undone)
        return off

    def _odds(self, room: Room, player: Player | None = None, base: list | None = None) -> list:
        """The wheel's odds in a room (or the event tiles', `base`: Hub.tile_odds): without the slots
        its rules leave with nothing to do (_rules_off), and for a player, without those they cannot
        use yet, leant by how far ahead of the others they are (_gap)."""
        base = self.odds if base is None else base
        off = self._rules_off(room) | fx.RETIRED_KINDS
        if player is not None:
            off |= self._useless(room, player)
        odds = [0 if fx.effect(i, None)["kind"] in off else w for i, w in enumerate(base)]
        if player is not None and not fx.master_ready(player.state.get("badges"), games.badges(player.game)):
            odds = [0 if fx.effect(i, None).get("item") == fx.MASTER_BALL else w for i, w in enumerate(odds)]
        # (A Nuzlocke's dead stay dead, but for one of the wheel's revives, very rare: the
        # revives' slot no likelier than effects.NUZLOCKE_REVIVE_WEIGHT, and one at a time.)
        if room.rules["mode"] in rules_mod.NUZLOCKE:
            odds = [min(w, fx.NUZLOCKE_REVIVE_WEIGHT) if fx.effect(i, None).get("item") in fx.REVIVE_ITEMS else w
                    for i, w in enumerate(odds)]
        odds = self._event_odds(room, odds if any(odds) else list(base))  # (the Blessed and Cursed wheels)
        return fx.tilt(odds, self._gap(room, player), room.rules["lean"] / 100) if player is not None else odds

    def _bonus_chance(self, room: Room, player: Player) -> int:
        """A player's chance of a bonus at the wheel now, in percent (the pages show it)."""
        odds = self._odds(room, player)
        return round(100 * sum(w for i, w in enumerate(odds) if fx.SLOTS[i][0]) / sum(odds))

    @staticmethod
    def _gap(room: Room, player: Player) -> float:
        """How far ahead of the room a player is in the story, for the wheel's lean (effects.tilt):
        their game's progress (0 to 100) minus the mean of everyone's in the room, so it is the
        gaps that count, not the places. 0 while fewer than two games say theirs."""
        known = [p.state["progress"] for p in room.players.values() if "progress" in p.state]
        if len(known) < 2 or "progress" not in player.state:
            return 0
        return player.state["progress"] - sum(known) / len(known)

    def _prize(self, index: int, player: Player) -> dict:
        """Slot `index`'s prize for a player: its tier after their badges, of those on their game's
        way to its finish (games.badges: HeartGold and SoulSilver have 16); in a Nuzlocke, one
        revive at most (effects.one_revive)."""
        return self._capped(self.rooms.get(player.room), fx.effect(index, player.state.get("badges"), games.badges(player.game)))

    @staticmethod
    def _capped(room, effect: dict) -> dict:
        """An effect as a room gives it: in a Nuzlocke, one revive at most (effects.one_revive),
        a doubling's or an auction's too."""
        return fx.one_revive(effect) if room and room.rules["mode"] in rules_mod.NUZLOCKE else effect

    @staticmethod
    def _has(room: Room) -> set:
        """What every game of the room can do (their caps' "has"): a game that does not say, and a
        room with no game yet, as its pair's build does (games.Family.has)."""
        known = [p.has if p.has is not None else set(games.has(p.game)) for p in room.players.values()]
        if not known and room.game is None:
            return set(games.FEATURES)  # (no game known yet: everything, until one says otherwise)
        return set.intersection(*known) if known else set(games.has(room.game))

    @staticmethod
    def _never(player: Player) -> set:
        """The slots a player's game can never do: those it does not say it can (its caps), the
        relay's that need what it cannot (games.KIND_NEEDS: money to steal...)."""
        can = player.caps if player.caps is not None else fx.LEGACY_KINDS
        has = player.has if player.has is not None else games.has(player.game)
        off = (fx.GAME_KINDS - can) | {k for k, needs in games.KIND_NEEDS.items() if not needs <= has}
        return off | ({"steal"} if "money" not in can else set()) | ({"egg"} if "givemon" not in can else set())

    def _cant(self, room: Room) -> list:
        """The slots no game of the room can ever do: the pages leave them out."""
        each = [self._never(p) for p in room.players.values()]
        return sorted(set.intersection(*each)) if each else []

    @staticmethod
    def _maps(room: Room) -> str | None:
        """The room's pair's maps' table (games.Family.maps), None while there is none."""
        fam = games.family(room.game)
        return fam.maps if fam else None

    def _walkable(self, room: Room) -> frozenset:
        """The towns and routes of the room's pair, where event tiles go."""
        return self.walkable if self.walkable is not None else walkable_maps(self._maps(room))

    @staticmethod
    def _useless(room: Room, player: Player) -> set:
        """The slots a player cannot use yet: on their team with no Pokemon (a shuffle with one),
        at rivals (or the hot potato, to pass to one) with no rival in the room, a duel before their first badge or with no rival who
        has one (duels.ready), a teleport where their game says it could strand them (a building,
        a cave, with a partner along...: its "tp", frontend/mp_game.h), and what their game cannot do
        at all (its "caps": each game's table says what it knows, frontend/mp_game.h)."""
        mons = [m for m in player.party if not m[5]]
        mate = rules_mod.teammate(room.rules, player.name)
        rivals = [p for p in room.players.values() if p is not player and p.name != mate]
        off = set()
        if not mons:
            off |= {"heal", "halfhp", "poison", "sleep"}
        if len(mons) < 2:
            off.add("shuffle")
        if not rivals:
            off |= set(fx.RIVALS) | {"potato"}
        if not duels.ready(player.state.get("badges")) or not any(duels.ready(r.state.get("badges")) for r in rivals) \
                or room.duels or room.duel_ep == room.race.episode:  # (one an episode: they broke the race's pace, 21 November 2026)
            off.add("duel")
        if not player.state.get("tp"):
            off.add("teleport")
        return off | Hub._never(player)

    def set_odds(self, weights) -> list:
        """The organiser's odds for the wheel's slots (and the event tiles' surprises)."""
        try:
            self.odds = fx.check_weights(weights)
        except ValueError as e:
            raise RaceError(str(e))
        return self.odds

    def set_mission_odds(self, weights) -> list:
        """The organiser's odds for a mission's prize (the wheel's bonuses, their own weights)."""
        try:
            self.mission_odds = fx.check_mission_weights(weights)
        except ValueError as e:
            raise RaceError(str(e))
        return self.mission_odds

    def set_tile_odds(self, weights) -> list:
        """The organiser's odds for the event tiles' surprises (the wheel's slots, their own weights)."""
        try:
            self.tile_odds = fx.check_weights(weights)
        except ValueError as e:
            raise RaceError(str(e))
        return self.tile_odds

    def rares_of(self, family: str) -> list:
        """A pair's rare Pokemon, for the wheel's Rencontre rare and the Migration event."""
        return self.rares.get(family) or games.default_rares(family)

    def set_rares(self, family, species) -> list:
        """The organiser's rare Pokemon for a pair (its games' species, each once, MAX_RARES at most);
        None for the list as it comes."""
        fam = games.FAMILIES.get(family) if isinstance(family, str) else None
        if fam is None:
            raise RaceError("no such game")
        if species is None:
            self.rares.pop(family, None)
            return self.rares_of(family)
        if not isinstance(species, list) or not all(type(s) is int and 1 <= s <= fam.species for s in species):
            raise RaceError("rare Pokemon must be this game's species")
        chosen = list(dict.fromkeys(species))
        if not 1 <= len(chosen) <= games.MAX_RARES:
            raise RaceError("from 1 to %d rare Pokemon" % games.MAX_RARES)
        self.rares[family] = chosen
        return chosen

    def _deliver(self, now: float) -> list:
        """The wheels' effects whose time has come, to their player (kept until they are back, if
        they left; dropped with the room)."""
        out, waiting = [], []
        for p in self.pending:
            room = self.rooms.get(p.room)
            found = [pl for pl in room.players.values() if pl.name == p.player] if room else []
            if p.due > now or (room and not found):
                waiting += [p] if room else []
                continue
            if found:
                room.note(p.player, p.note, "wheel", p.effects[0].get("info", "") if p.effects else "")
                for effect in p.effects:
                    out += self._effects(found[0], effect)
        self.pending = waiting
        return out

    def set_icon(self, room_code, name, icon) -> None:
        """A player's icon on the map (web/map.js's PLAYER_ICONS), kept by name across reconnections."""
        room = self._existing(room_code)
        player = self._player(room, name)
        if isinstance(icon, bool) or not isinstance(icon, int) or not 0 <= icon < ICON_COUNT:
            raise RaceError("no such icon")
        room.icons[player.name] = icon

    @staticmethod
    def _give_colour(room: Room, name: str) -> None:
        """A player's colour for the race (Room.colours), kept by name across reconnections, episodes
        and restarts: the one they had, unless a player here has it now; else the first no one else
        has, else the first no one here has (an absent player's, who gets another when back)."""
        here = {room.colours.get(p.name) for p in room.players.values() if p.name != name}
        if room.colours.get(name) in set(range(COLOUR_COUNT)) - here:
            return
        kept = {c for n, c in room.colours.items() if n != name}
        free = [c for c in range(COLOUR_COUNT) if c not in here]
        # shortcut: with --max-players above COLOUR_COUNT colours repeat; add colours if rooms grow.
        room.colours[name] = next((c for c in free if c not in kept), free[0] if free else 0)

    def set_colour(self, room_code, name, colour) -> list:
        """The organiser's choice of a player's colour, for this race: whoever had it takes theirs.
        Returns the peer messages that tell the games."""
        room = self._existing(room_code)
        player = self._player(room, name)
        if isinstance(colour, bool) or not isinstance(colour, int) or not 0 <= colour < COLOUR_COUNT:
            raise RaceError("no such colour")
        old = room.colours[player.name]
        swapped = [n for n, c in room.colours.items() if c == colour and n != player.name]
        for n in swapped:
            room.colours[n] = old
        room.colours[player.name] = colour
        changed = [p for p in room.players.values() if p.name in swapped or p is player]
        return [(other.id, p.peer_message(room)) for p in changed for other in room.players.values() if p.id in other.shown]

    def give(self, room_code, name, index) -> tuple[dict, list]:
        """One of the wheel's slots, chosen by the organiser (its index), at once; its prize after
        the player's badges."""
        room = self._existing(room_code)
        player = self._player(room, name)
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(fx.SLOTS) \
                or fx.effect(index, None)["kind"] in fx.RETIRED_KINDS:
            raise RaceError("no such effect")
        effect = self._prize(index, player)
        room.note(player.name, "Donné par l'organisation : " + effect["label"], "wheel", effect.get("info", ""))
        return effect, self._effects(player, {**effect, "src": "DONNE PAR L ORGANISATION"})

    def events_action(self, room_code, action, body: dict) -> dict:
        """The organiser's event tiles: scatter some at random, add or remove one, clear them all."""
        room = self._existing(room_code)
        ev = room.events
        try:
            if action == "scatter":
                if not room.rules["events"]:
                    raise RaceError("the event tiles are off in the mutator")
                count = body.get("count")
                if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= fx.MAX_EVENTS:
                    raise RaceError("1 to %d tiles" % fx.MAX_EVENTS)
                spots, steps, land = self._reach(room, list(room.players.values()))
                return {"placed": ev.scatter(count, spots, self.rng), "steps": steps, "terrain": land is not None}
            if action == "add":
                x, z = body.get("x"), body.get("z")
                if not all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 32 * 30 for v in (x, z)):
                    raise RaceError("bad tile")
                return {"tile": ev.add(x, z).public()}
            if action == "remove":
                if not ev.remove(body.get("id")):
                    raise RaceError("no such tile")
                return {}
            if action == "clear":
                ev.tiles.clear()
                return {}
        except ValueError as e:
            raise RaceError(str(e))
        raise RaceError("unknown action")

    def revived(self, player: Player) -> None:
        """One of the wheel's revives used in a player's game (its "revived", before the party it
        brings round): in a Nuzlocke, the dead Pokemon whose HP comes back next lives again
        (rules.Tracker.revives), for a while (REVIVE_WINDOW: a Pokemon Center's healing later
        brings none back). No more than the wheel gave them (rules.Tracker.given)."""
        room = self.rooms.get(player.room)
        if room is not None and room.tracker.given.get(player.name, 0) > 0:
            room.tracker.given[player.name] -= 1
            player.revive_times.append(self.clock())

    def set_party(self, player: Player, msg: dict) -> list:
        """The player's party, for the race page and the rules: up to six [species, level, hp, max
        hp, status, egg (, personality, met location (, shiny))]. Returns the knock-outs the rules order."""
        mons = msg.get("mons")
        if not (isinstance(mons, list) and len(mons) <= 6 and all(
                isinstance(m, list) and len(m) in (6, 8, len(PARTY_FIELDS))  # (a game of before the shiny: 8)
                and all(isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi for v, (lo, hi) in zip(m, PARTY_FIELDS))
                for m in mons)):
            raise ProtocolError("bad party")
        player.party = mons
        room = self.rooms.get(player.room)
        if room is None:
            return []
        # (A duellist's knock-outs are the duel's, not the rules': a link battle gives the Pokemon
        # back as they were, and the rules follow on from there once it is over.)
        if any(d.fighting and player.name in (d.by, d.against) for d in room.duels):
            return []
        # (Each revive said lives its own minute: one said long ago and used on no dead one is gone.)
        times = [t for t in player.revive_times if self.clock() - t <= REVIVE_WINDOW]
        room.tracker.revives[player.name] = len(times)
        where = rules_mod.town_zone(player.state["map"], self._maps(room)) if "map" in player.state else ""  # (for one given)
        notes, knock = room.tracker.update(self._event_rules(room), player.name, mons, where)  # (the Hardcore's deaths)
        player.revive_times = times[len(times) - room.tracker.revives.pop(player.name):]  # (the oldest used first)
        for text in notes:
            room.note(player.name, text, "rule")
        self._bingo_party(room, player)  # (levels, K.O.s: the bingo's, strategy.py)
        out = []
        for owner, pid in room.tracker.died:  # (its game says which, and in a Soul-Link the pair lost with it)
            dead = room.tracker.mons[owner][pid]
            said = {"kind": "note", "hud": overlay_text("%s : %s MORT" % ("HARDCORE" if dead.hardcore else "NUZLOCKE", rules_mod.species_name(dead.species)))}
            linked = room.tracker.link(room.rules, owner, pid) if room.rules["mode"] in rules_mod.SOULLINK and room.rules["format"] == "2v2" else None
            if linked:
                said["hint"] = overlay_text("SA PAIRE %s DE %s EST PERDUE" % (rules_mod.species_name(room.tracker.mons[linked[0]][linked[1]].species), linked[0]))
            out += self._effects(player, said)
        for name, pid, why in knock:
            for target in (p for p in room.players.values() if p.name == name):
                # (A dead one healed since, at a Pokemon Center or by an event, goes back to K.O. with
                # no words: its death was said when it died.)
                ko = {"kind": "ko", "pid": pid, "hud": {"catch": "NUZLOCKE : CAPTURE INTERDITE",
                      "trade": "SOUL-LINK : ECHANGE INTERDIT", "legend": "SOUL-LINK : LEGENDAIRE EN ATTENTE",
                      "egg": "SOUL-LINK : OEUF EN ATTENTE",
                      "before": "NUZLOCKE : D AVANT LA COURSE", "gift": "NUZLOCKE : DON INTERDIT",
                      "second": "DEUXIEME CHANCE : K.O.", "wait": "SOUL-LINK : EN ATTENTE DE SA PAIRE",
                      "lost": "SOUL-LINK : SANS PAIRE POSSIBLE"}.get(why, "")}
                if why == "lost":
                    ko["hint"] = "TON COEQUIPIER A RATE LA SIENNE"
                if why in ("legend", "egg"):
                    ko["hint"] = "IL ATTEND CELUI DE TON COEQUIPIER"
                if why == "wait":
                    ko["hint"] = "SA PAIRE DOIT SORTIR DU PC"
                if why == "before":
                    ko["hint"] = "PAS CAPTURE PENDANT CELLE-CI"
                if why == "gift":
                    ko["hint"] = "RECU DANS UNE ZONE DEJA FAITE"
                if why == "link":  # (which one, and the one in this player's game it falls with)
                    mine, theirs = room.tracker.fallen(room.rules, name, pid)
                    ko["hud"] = overlay_text("LIEN D AME : %s K.O." % rules_mod.species_name(mine))
                    ko["hint"] = overlay_text("%s DE %s EST TOMBE" % (rules_mod.species_name(theirs), rules_mod.teammate(room.rules, name) or player.name))
                out += self._effects(target, ko)
        # (The log has the deaths in its own words already.)
        self._quiet.update(m["id"] for _, m in out if m["t"] == "effect" and (m.get("kind") == "note" or not m.get("hud")))
        # (One given may have done the zone; and a camp with none left alive has lost: camps.py.)
        return out + self._catch_here(room, player) + self._camp_check(room, player.name)

    def set_rules(self, room_code, body: dict) -> dict:
        """The organiser's mutator for a room, at any time: the Pokemon followed so far and their
        deaths stay (a reset of the race starts them again)."""
        if not isinstance(room_code, str) or not ROOM_RE.match(room_code.upper()):
            raise RaceError("bad room code")
        room = self._room(room_code.upper(), None)
        try:
            room.rules = self.saved_rules[room.code] = rules_mod.check(body)
        except ValueError as e:
            raise RaceError(str(e))
        return room.rules

    def _reach(self, room: Room, players: list) -> tuple:
        """Where these players can get to in what is left of the episode (all of the next one, before
        it starts), from where they are (or went indoors): a list of spots for each, the steps, and
        the terrain it was worked out on (None: by whole maps)."""
        if not room.matrix:
            raise RaceError("no game has sent the map yet (a player must be outdoors)")
        starts = [p.outdoor for p in players if p.outdoor]
        if not starts:
            raise RaceError("no player has been outdoors yet, so where they can go is not known")
        race = room.race
        seconds = race.left() if race.state in (race_mod.RUNNING, race_mod.PAUSED) else race.duration
        steps = int(seconds / 60 * fx.STEPS_PER_MINUTE)
        if steps <= terrain.NEAREST_STEPS:
            raise RaceError("too little of the episode is left to get to a tile")
        land = self.roms.get(room.game)
        if land is not None and not land.matches(room.matrix):
            land = None  # (the ROM is not this game's: by whole maps instead)
        return [terrain.spots(land, room.matrix, start, steps, self._walkable(room)) for start in starts], steps, land

    def _catch_up(self, room: Room) -> None:
        """At an episode's start: bonus-only tiles within reach of the players furthest behind."""
        count = room.rules["catch_up"]
        progress = {p.name: (p.state.get("badges", 0), sum(m[1] for m in p.party if not m[5]))
                    for p in room.players.values()}
        behind = rules_mod.trailing(room.rules, progress)
        if not count or not behind or not room.rules["events"]:
            return
        who = ", ".join(behind)
        try:
            spots, _, _ = self._reach(room, [p for p in room.players.values() if p.name in behind])
            placed = room.events.scatter(count * len(behind), spots, self.rng, bonus=True)
        except (RaceError, ValueError) as e:
            room.note(who, "Pas de cases de rattrapage : " + str(e), "event")
            return
        room.note(who, "Rattrapage : %d case(s) bonus à portée" % placed, "event")

    def _episode_tiles(self, room: Room) -> None:
        """At an episode's start, after the catch-up's: the rules' tiles for every player, each within
        their own reach (bonuses and maluses alike, as the organiser's scattered ones)."""
        count = room.rules["episode_tiles"]
        players = list(room.players.values())
        if not count or not players or not room.rules["events"]:
            return
        try:
            spots, _, _ = self._reach(room, players)
            placed = room.events.scatter(count * len(spots), spots, self.rng)
        except (RaceError, ValueError) as e:
            room.note(EVERYONE, "Pas de cases d'épisode : " + str(e), "event")
            return
        room.note(EVERYONE, "Cases d'épisode : %d case(s) à portée des joueurs" % placed, "event")

    def set_matrix(self, player: Player, msg: dict) -> None:
        """The outdoors' grid of maps, from the first game that is outside (the same for all), kept
        for the next time (known_grid)."""
        room = self.rooms.get(player.room)
        if room is None or room.matrix is not None or msg.get("mx") != 0:
            return
        room.matrix = check_grid(msg)
        if self.grids is not None and room.game:
            try:
                self.grids.mkdir(exist_ok=True)
                (self.grids / f"{games.family_key(room.game)}.grid.json").write_text(json.dumps(room.matrix), encoding="utf-8")
            except OSError as e:
                print(f"[pokerace] cannot keep the map's grid: {e}", flush=True)

    def known_grid(self, game: str) -> dict | None:
        """A game's outdoors grid without waiting for a player outside: from its ROM (--roms), or as
        one of its games sent it before."""
        land = self.roms.get(game)
        if land is not None:
            return {"w": land.width, "h": land.height, "cells": list(land.cells)}
        if self.grids is None:
            return None
        try:
            return check_grid(json.loads((self.grids / f"{games.family_key(game)}.grid.json").read_text(encoding="utf-8")))
        except (OSError, ValueError, ProtocolError):
            return None

    def encounter(self, player: Player, msg: dict) -> list:
        """A wild battle's Pokemon, from the player's game (Nuzlocke): its zone's first may be caught,
        a shiny or a fixed one always, any other not. The game is told which: a word in battle, and
        for a Pokemon not to catch, its Balls refused (multiplayer.h). Not counted: no Ball yet, and
        the battles that are no catch of the player's own (the game does not send them)."""
        room = self.rooms.get(player.room)
        if room is None:
            return []
        e = check_encounter(msg)
        where = rules_mod.zone(e["map"], self._maps(room))
        self._bingo_wild(room, player, where, e["pid"], bool(e["fish"]), bool(e["balls"]))  # (in every mode: the bingo's, strategy.py)
        if room.rules["mode"] not in rules_mod.NUZLOCKE:
            return []
        mate = self._mate(room, player)
        owed = room.tracker.owed.get(player.name, {}).get(where) if where not in room.tracker.shinies.get(player.name, {}) else None
        how = room.tracker.encounter(player.name, where, e["pid"], e["species"], bool(e["shiny"]), bool(e["roamer"]), bool(e["balls"]),
                                     games.fixed(player.game), mate, bool(e["rolled"]))
        mon, place = rules_mod.species_name(e["species"]), rules_mod.zone_name(where)
        if how == "first":
            room.note(player.name, "🌿 1re rencontre à %s : %s, le seul capturable ici" % (place, mon), "rule")
            effect = {"kind": "note", "hud": "NUZLOCKE : 1RE RENCONTRE ICI", "hint": "LE SEUL QUE TU PEUX ATTRAPER ICI"}
        elif how == "shiny":
            room.note(player.name, "✨ %s chromatique à %s : capture permise" % (mon, place), "rule")
            effect = {"kind": "note", "hud": "NUZLOCKE : CHROMATIQUE, CAPTURE OK"}
        elif how == "fixed":
            room.note(player.name, "📌 %s, Pokémon fixe : capture permise" % mon, "rule")
            effect = {"kind": "note", "hud": "NUZLOCKE : POKEMON FIXE, CAPTURE OK"}
        elif how == "again":
            hint = "TON CHROMATIQUE D ICI EST PASSE" if e["shiny"] else "TA 1RE RENCONTRE ICI EST PASSEE"
            effect = {"kind": "nocatch", "pid": e["pid"], "hud": "NUZLOCKE : PAS DE CAPTURE ICI", "hint": hint}
        elif how == "lost":
            room.note(player.name, "💔 1re rencontre à %s : %s, pas de capture, %s a raté la sienne ici" % (place, mon, mate), "rule")
            effect = {"kind": "nocatch", "pid": e["pid"], "hud": "SOUL-LINK : PAS DE CAPTURE ICI",
                      "hint": overlay_text("%s A RATE LA SIENNE ICI" % mate)}
        else:
            return []
        found = owed is not None and e["shiny"] and how in ("first", "shiny")
        out = self._found_owed(room, player, owed, mon, place) if found else []
        # (Its game makes the owed one first where it is owed, then the wheel's: frontend/mp_game.h, ShinyTaken.)
        spun = e["shiny"] and not found and bool(room.tracker.wheel.get(player.name)) and room.tracker.wheel[player.name].pop(0)
        if found:
            effect = {"kind": "note", "hud": "SOUL-LINK : TON SHINY ATTITRE",
                      "hint": overlay_text("LIE AU %s DE %s" % (rules_mod.species_name(owed["species"]), owed["by"]))}
        elif spun and how in ("first", "shiny"):
            effect = {**effect, "hint": self._spun_shiny(room, player, mate, spun, e["pid"], e["species"], out)}
        elif e["shiny"] and how in ("first", "shiny") and not spun and self._owe_shiny(room, player, mate or self._away_mate(room, player),
                                                                                       where, e["species"], out):
            effect = {**effect, "hint": overlay_text("%s EN AURA UN ICI, LIE AU TIEN" % (mate or self._away_mate(room, player)))}
        said = self._effects(player, effect)
        self._quiet.update(m["id"] for _, m in said if m["t"] == "effect")
        return said + self._catch_here(room, player) + out

    def _spun_shiny(self, room: Room, player: Player, mate: str, key: str, pid: int, species: int, out: list) -> str:
        """A Soul-Link player's shiny of the wheel met (the Shiny slot gives the teammate one too,
        Hub._effects): linked to the teammate's of the same spin wherever met, and so owing no other
        (Hub._owe_shiny). The words for this player's game; the teammate's added to `out`."""
        t, mon = room.tracker, rules_mod.species_name(species)
        t.keyed.setdefault(player.name, {})[pid] = {"key": key, "species": species}
        theirs = next((k["species"] for k in t.keyed.get(mate, {}).values() if k["key"] == key), None)
        if theirs is None:
            room.note(player.name, "✨ Shiny de la roue : %s de %s, lié au chromatique que %s aura" % (mon, player.name, mate), "rule")
            return overlay_text("LIE AU PROCHAIN SHINY DE " + mate)
        room.note(player.name, "✨ Shiny de la roue : %s de %s, lié au %s de %s" % (mon, player.name, rules_mod.species_name(theirs), mate), "rule")
        out += [m for p in room.players.values() if p.name == mate
                for m in self._effects(p, {"kind": "note", "hud": "SOUL-LINK : SHINY LIE",
                                           "hint": overlay_text("%s DE %s, LIE A TON %s" % (mon, player.name, rules_mod.species_name(theirs)))})]
        return overlay_text("LIE AU %s DE %s" % (rules_mod.species_name(theirs), mate))

    def _found_owed(self, room: Room, player: Player, owed: dict, mon: str, place: str) -> list:
        """A Soul-Link player's owed shiny met (Hub._owe_shiny's): the log, and their teammate's game told."""
        by = rules_mod.species_name(owed["species"])
        room.note(player.name, "✨ %s trouve son chromatique attitré à %s : %s, lié au %s de %s" % (player.name, place, mon, by, owed["by"]), "rule")
        return [m for p in room.players.values() if p.name == owed["by"]
                for m in self._effects(p, {"kind": "note", "hud": "SOUL-LINK : SHINY ATTITRE TROUVE",
                                           "hint": overlay_text("%s DE %s, LIE A TON %s" % (mon, player.name, by))})]

    def owed_shinies(self, player: Player) -> list:
        """The owed shinies a player has still to meet (Hub._owe_shiny's), to their game again as it
        says what it can (its "caps"): kept by the relay, so a game started again keeps them. No words:
        the game had them already."""
        room = self.rooms.get(player.room)
        if room is None or not (player.caps and "zoneshiny" in player.caps):
            return []
        t = room.tracker
        return [m for zone_ in t.owed.get(player.name, {}) if zone_ not in t.shinies.get(player.name, {})
                for m in self._effects(player, self._owed_effect(room, zone_))]

    def _owed_effect(self, room: Room, zone_: str, **words) -> dict:
        """The "shiny" effect of a zone's owed shiny, for its game (frontend/mp_game.h, OweShiny)."""
        maps = rules_mod.maps_of(zone_, self._maps(room))
        return {"kind": "shiny", "linked": True, "maps": "|".join(map(str, maps)), **words}

    def _owe_shiny(self, room: Room, player: Player, mate: str | None, where: str, species: int, out: list) -> bool:
        """A Soul-Link player's shiny of a zone (the shiny clause's): their teammate is owed one
        there, their next random wild Pokemon in that zone made shiny by their game (its "shiny"
        effect with the zone's maps: frontend/mp_game.h, OweShiny), the two linked (Tracker.link).
        Once a zone, and not when the teammate has had theirs there. Kept by the relay till it is
        met: a game away now, or started again, gets it as it comes (Hub.owed_shinies). Whether it
        is owed; the words to the teammate's game added to `out`."""
        t = room.tracker
        if mate is None or where in t.shinies.get(mate, {}) or where in t.owed.get(mate, {}) or not rules_mod.maps_of(where, self._maps(room)):
            return False
        them = next((p for p in room.players.values() if p.name == mate), None)
        place = rules_mod.zone_name(where)
        if them is not None and not (them.caps and "zoneshiny" in them.caps):
            room.note(mate, "✨ Soul-Link : chromatique de %s à %s, celui de %s n'a pas pu être préparé (jeu trop ancien)"
                      % (player.name, place, mate), "rule")
            return False
        t.owed.setdefault(mate, {})[where] = {"by": player.name, "species": species}
        room.note(mate, "✨ Soul-Link : %s a un chromatique à %s, %s y aura le sien (son prochain sauvage là-bas%s)"
                  % (player.name, place, mate, "" if them else ", dès que son jeu revient"), "rule")
        if them is not None:
            out += self._effects(them, self._owed_effect(room, where, hud="SOUL-LINK : SHINY ATTITRE", hint=overlay_text("TON PROCHAIN SAUVAGE A " + place),
                                                         src=overlay_text("%s DE %s" % (rules_mod.species_name(species), player.name))))
        return True

    @staticmethod
    def _away_mate(room: Room, player: Player) -> str | None:
        """A Soul-Link player's teammate away now (out of the team till back: Hub._team_away)."""
        if room.rules["mode"] not in rules_mod.SOULLINK or room.rules["format"] != "2v2":
            return None
        return next((n for n, team in room.away.items() if n != player.name and player.name in room.rules["teams"].get(team, [])), None)

    @staticmethod
    def _mate(room: Room, player: Player) -> str | None:
        """A Soul-Link player's teammate, whose zones' first encounters go with theirs (rules.Tracker)."""
        soullink = room.rules["mode"] in rules_mod.SOULLINK and room.rules["format"] == "2v2"
        return rules_mod.teammate(room.rules, player.name) if soullink else None

    def _catch_here(self, room: Room, player: Player) -> list:
        """Whether the player may catch a Pokemon where they are (anywhere, but in a Nuzlocke a zone
        whose first catch is still to make), for their game when it changes: the wheel's rare
        encounter waits for such a place (frontend/mp_game.h, EnteredWildMon)."""
        if "map" not in player.state:
            return []
        here = room.rules["mode"] not in rules_mod.NUZLOCKE or room.tracker.catchable(
            player.name, rules_mod.zone(player.state["map"], self._maps(room)), self._mate(room, player))
        if here == player.catch_here:
            return []
        player.catch_here = here
        return [(player.id, {"t": "catch", "here": int(here)})]

    def effect_done(self, player: Player, msg: dict) -> None:
        if msg.get("id") in self._quiet:
            self._quiet.discard(msg.get("id"))
            return
        room = self.rooms.get(player.room)
        if room is not None and isinstance(msg.get("hud"), str):
            room.note(player.name, ("Appliqué : " if msg.get("ok") else "Pas appliqué : ") + msg["hud"][:60].lower(), "done")

    def _room(self, code: str, game: str | None) -> Room:
        room = self.rooms.get(code)
        if room is None:
            if len(self.rooms) >= MAX_ROOMS:
                raise ProtocolError("too many rooms")
            # (A room the organiser makes first plays the one game whose map the relay knows, so its
            # page has the map, its towns and its tiles before any game joins.)
            game = game or self.only_game()
            room = self.rooms[code] = Room(code, game, Race(self.minutes, self.clock), run=self.rng.randrange(1, 2**31),
                                           matrix=self.known_grid(game) if game else None)
            room.rules = self.saved_rules.get(code, room.rules)
        return room

    def only_game(self) -> str | None:
        """The game whose outdoors the relay can draw, from its ROM (--roms) or a grid kept, if there
        is just one (Platinum: terrain.GAMES)."""
        found = {games.family_key(c) for c in self.roms.roms if games.family_key(c) in terrain.GAMES}
        if self.grids is not None:
            found |= {p.name[:3] for p in self.grids.glob("*.grid.json")}
        return found.pop() if len(found) == 1 else None

    def join(self, room_code: str, name: str, game: str, build: int = 0) -> tuple[Player, list]:
        room = self.rooms.get(room_code)
        if room is not None:
            if room.game is not None and not same_game(room.game, game):
                raise ProtocolError("this room plays %s" % room.game)
            if len(room.players) >= self.max_players:
                raise ProtocolError("room full")
            if any(p.name == name for p in room.players.values()):
                raise ProtocolError("name taken")
        room = self._room(room_code, game)
        if room.game is None:
            room.game = game
        if room.matrix is None:
            room.matrix = self.known_grid(room.game)
        if not room.players and room.empty_since is not None:
            self._hold_plays(room.plays, self.clock() - room.empty_since)
            room.empty_since = None
        player = Player(self._next_id, name, game, room_code, build=build)
        self._next_id += 1
        self._give_colour(room, name)
        out = [(player.id, {"t": "welcome", "id": player.id, "room": room_code, "max": self.max_players}),
               (player.id, self._race_message(room, player))]
        # A game older than the newest one seen (the organiser builds the friends' games: theirs is
        # the newest) is told so; when a newer one joins, the older ones already there are told too.
        if build > self.newest_build:
            self.newest_build = build
            older = [p for r in self.rooms.values() for p in r.players.values() if 0 < p.build < build]
        else:
            older = [player] if 0 < build < self.newest_build else []
        for p in older:
            print(f"[pokerace] {p.name}'s game is older than the newest one seen: send them pokerace-maj", flush=True)
            out.append((p.id, OUTDATED))
        # The newcomer learns where everyone it may see already is.
        for p in room.players.values():
            if p.state and self._sees(room, player, p):
                player.shown.add(p.id)
                out.append((player.id, p.peer_message(room)))
        room.players[player.id] = player
        self._team_back(room, name)
        # (The episode's event, and a player who comes back their timed effects, for the time left.)
        return player, out + self._event_send(room, player) + underway.resume(self, room, player)

    def _clear_games(self, room: Room) -> list:
        """The games' lasting effects stopped (the random events', the wheel's, a bonus waiting for
        the next wild Pokemon): for the organiser's reset and the game's finish. Only to the games
        that say they can (a game of before keeps them until they run out)."""
        room.timed = []
        out = []
        for p in room.players.values():
            if p.caps and "clear" in p.caps:
                out.append((p.id, {"t": "effect", "id": self._next_effect, "kind": "clear", "hud": ""}))
                self._next_effect += 1
        return out

    def race_action(self, room_code: str, action: str, minutes=None, episode=None, left=None) -> tuple[dict, list]:
        """The organiser's start, pause, reset, finish (the game over: all of it forgotten),
        duration, or the race set to an episode and the seconds `left` of it. Returns the race and
        what to send."""
        if not isinstance(room_code, str) or not ROOM_RE.match(room_code.upper()):
            raise RaceError("bad room code")
        room = self._room(room_code.upper(), None)
        race, extra = room.race, []
        if action == "start":
            if room.rules["duel_pause"] and any(d.fighting for d in room.duels):
                raise RaceError("a duel is on: say who won it first (or cancel it)")
            new_episode = race.state in (race_mod.IDLE, race_mod.OVER)
            race.start()
            if new_episode:
                extra = self._roll_event(room)
                self._catch_up(room)
                self._episode_tiles(room)
                room.marks = {p.name: self._mark(room, p) for p in room.players.values()}
                self._assign_missions(room)
        elif action == "pause":
            race.pause()
        elif action == "bug":
            race.bug_pause()
        elif action in ("reset", "finish"):
            race.reset()
            extra = self._clear_games(room)
            room.vision, room.shields, room.duels, room.watch, room.duel_ep = {}, set(), [], playtime.Watch(), None
            room.mirrors, room.plays = set(), strategy.Plays()
            room.run = self.rng.randrange(1, 2**31)
            room.finish, room.marks = [], {}
            extra += self._tell(room, [n for n, on in room.over.items() if on], False)  # (no GAME OVER left: camps.py)
            room.over = {}
            # (The colours are for a race: those here keep theirs, the absent players' are free again.)
            room.colours = {p.name: room.colours[p.name] for p in room.players.values() if p.name in room.colours}
            room.event_list, room.event_seen, room.event_mad, room.event_bipolar = [], set(), False, False
            # (A new race: its deaths start again, from the parties as they are; the games send
            # theirs again only when it changes.)
            room.tracker = rules_mod.Tracker()
            for p in room.players.values():
                room.tracker.update(rules_mod.check(rules_mod.DEFAULT), p.name, p.party)
            if action == "finish":
                # (Its log, wheels and event tiles too, and the relay's file with it; its rules, its
                # episodes' length and its icons stay, for the next game.)
                room.log, room.spins, room.events = [], [], fx.Events()
                self.pending = [p for p in self.pending if p.room != room.code]
            for p in room.players.values():  # (then by the room's rules: those of before the race out at once)
                extra += self.set_party(p, {"mons": p.party})
        elif action == "duration":
            race.set_minutes(minutes)
        elif action == "set":
            race.set_position(episode, left)
        else:
            raise RaceError("unknown action")
        return race.snapshot(), [(p.id, self._race_message(room, p)) for p in room.players.values()] + extra

    def _race_message(self, room: Room, player: Player) -> dict:
        """The race for a player's game. In a duel's battle mode (the mutator's duel_pause) its
        duellists' games run (state "duel", the clock still) while the others' wait, and all are
        told who duels. In the organiser's bug pause every game runs that way, at the race's speed
        (the games slow to x1 only for a duel named)."""
        msg = {**room.race.message(), **({"locked": 1, "run": room.run} if room.rules["locks"] else {}),
               **({"clock": self.wall()} if room.rules["same_time"] else {}),
               **({"speed": room.rules["speed"]} if room.rules["speed"] != 1 else {})}
        duel = next((d for d in room.duels if d.fighting), None) if room.rules["duel_pause"] else None
        told = {"duel": f"{duel.by} VS {duel.against}"} if duel else {}
        recap = self._recap_for(room) if room.race.state == race_mod.OVER and room.rules["recap"] else ""
        msg = {**msg, **({"recap": recap} if recap else {})}
        if room.race.bug or (duel and player.name in (duel.by, duel.against)):
            return {**msg, **told, "state": "duel"}
        if player.name in room.leaving and room.race.holding:
            return {**msg, "state": "duel", "duel": "FINI"}  # (the duel first, then the pause: _back_from_duels)
        return {**msg, **told}

    def duel_action(self, room_code, body: dict) -> tuple[dict, list]:
        """The organiser's hand in a wheel's duel: "start" it against the rival its player chose (in
        battle mode, the duel_pause mutator, one chosen while the episode runs waits for its end: the
        race never stops for it, _duel_at_pause), say who "win"s (the winner takes a bonus kept by
        the loser, or chooses their malus: Strategy._duel_prize), or "cancel" it."""
        room = self._existing(room_code)
        duel = next((d for d in room.duels if d.id == body.get("id")), None)
        if duel is None:
            raise RaceError("no such duel")
        action, out = body.get("action"), []
        if action == "start":
            if duel.fighting:
                raise RaceError("the duel has started")
            if any(d.fighting for d in room.duels):
                raise RaceError("one duel at a time")
            by, against = self._player(room, duel.by), self._player(room, body.get("against") or duel.rival)
            if against is by:
                raise RaceError("a duel needs two players")
            if not duels.ready(against.state.get("badges")):
                raise RaceError("this rival has no badge yet")
            if room.rules["duel_pause"] and room.race.state == race_mod.RUNNING:
                if not duel.later:
                    duel.rival, duel.later = against.name, True
                    room.note(by.name, "⚔ Duel : %s défie %s, à la pause de fin d'épisode (%s)" % (by.name, against.name, duels.STAKE), "wheel")
                    for me, other in ((by, against), (against, by)):
                        out += self._effects(me, {"kind": "note", "hud": "DUEL CONTRE %s A LA PAUSE" % other.name,
                                                  "hint": "LE GAGNANT PREND UN BONUS OU UN MALUS", "src": "ROUE DE " + by.name})
                    out += self._brothers_after(room, by, against, duel)  # (theirs too, next, at the same pause)
                return duel.public(), out
            duel.against, duel.later = against.name, False
            self.duel_since[(room.code, duel.id)] = self.clock()
            room.note(by.name, "⚔ Duel : %s contre %s, au niveau %d (règle « Level %d » du Club Wi-Fi) : %s"
                      % (by.name, against.name, duels.LEVEL, duels.LEVEL, duels.STAKE), "wheel")
            for me, other in ((by, against), (against, by)):
                # (A game that can takes its player to the Club and, once they leave it, back where
                # they were: Black 2 and White 2, frontend/mp_give.h. The others walk there.)
                club = bool(me.caps and "club" in me.caps)
                out += self._effects(me, {"kind": "note", "hud": "DUEL CONTRE %s : %s CLUB WI-FI" % (other.name, "AU" if club else "VA AU"),
                                          "hint": "SINGLE, REGLE LEVEL %d%s" % (duels.LEVEL, ", PUIS SORS DU CLUB" if club else "")})
                if club:
                    out += self._effects(me, {"kind": "club"})
            out += self._brothers_after(room, by, against, duel)  # (the Brothers' duel: their teammates' too)
        elif action in ("win", "cancel"):
            if action == "win":
                if not duel.fighting:
                    raise RaceError("the duel has not started")
                if body.get("winner") not in (duel.by, duel.against):
                    raise RaceError("the winner is one of the duellists")
                winner, loser = (duel.by, duel.against) if body["winner"] == duel.by else (duel.against, duel.by)
                out += self._duel_prize(room, winner, loser) + self._bounty_hit(room, loser, winner)
            if duel.fighting and room.race.holding:
                # (A duellist still in the Club, or in its battle, plays on till back on the field:
                # the pause would freeze their game in there, its Wi-Fi link open, under the recap.)
                room.leaving.update({p.name: None for p in room.players.values() if p.name in (duel.by, duel.against) and p.state.get("field") == 0})
            room.duels.remove(duel)
            self.duel_since.pop((room.code, duel.id), None)
            out += self._duel_at_pause(room)  # (the next one chosen, if the race waits)
        else:
            raise RaceError("unknown action")
        return duel.public(), out + [(p.id, self._race_message(room, p)) for p in room.players.values()]

    def club_report(self, player: Player, report: dict) -> list:
        """What a duellist's game saw in the Wi-Fi Club (check_club, frontend/mp_give.h), settling
        their duel as the organiser's "win" does, its buttons then gone from the page:
        - their "no" to the Club's connection: the duel lost (the game has them back where they
          were), the other duellist told to leave the Club;
        - a battle there won or lost: its winner. The first report decides; the other duellist's
          says the same, and finds no duel left.
        A draw says nothing, nor a game that saw nothing: the organiser's buttons are for those."""
        room = self.rooms.get(player.room)
        duel = next((d for d in room.duels if d.fighting and player.name in (d.by, d.against)), None) if room else None
        if duel is None:
            return []
        other = duel.against if player.name == duel.by else duel.by
        out = []
        if "refused" in report:
            winner = other
            room.note(player.name, "⚔ Duel : %s a répondu non au Club Wi-Fi, duel perdu contre %s" % (player.name, other), "wheel")
            them = next((p for p in room.players.values() if p.name == other), None)
            if them:
                out = self._effects(them, {"kind": "note", "hud": overlay_text("%s A DIT NON AU CLUB" % player.name),
                                           "hint": "DUEL GAGNE : SORS DU CLUB"})
        else:
            if self.clock() - self.duel_since.get((room.code, duel.id), float("-inf")) < DUEL_SHORTEST_SECONDS:
                return []
            winner = player.name if report["won"] else other
            room.note(player.name, "⚔ Duel : résultat vu au Club Wi-Fi par le jeu de %s" % player.name, "wheel")
        return out + self.duel_action(room.code, {"id": duel.id, "action": "win", "winner": winner})[1]

    def set_wifi(self, player: Player, msg: dict) -> list:
        """A game's Wi-Fi profile (palpad.py): its friend code kept, and a new one sent to the room's
        other games for their Pal Pads."""
        profile = palpad.check_wifi(msg)
        if profile is None:
            raise ProtocolError("bad wifi")
        key = palpad.friend_key(*profile)
        room = self.rooms[player.room]
        if room.friend_keys.get(player.name) == key:
            return []
        room.friend_keys[player.name] = key
        room.note(player.name, "🤝 Code ami de %s : %s (ajouté à la liste d'amis des autres jeux)" % (player.name, palpad.friend_code(key)))
        return self.pal_pads(room.code)

    def pal_pads(self, room_code: str, only: Player | None = None) -> list:
        """The room's friend codes for each game that takes them (its caps' "palpad"), the others'
        (`only`: for that game alone), the players away too."""
        room = self.rooms.get(room_code)
        out = []
        for p in room.players.values() if room else ():
            others = [(name, key) for name, key in room.friend_keys.items() if name != p.name]
            if others and p.caps and "palpad" in p.caps and only in (None, p):
                out.append((p.id, {"t": "palpad", "friends": palpad.listing(others, overlay_text)}))
        return out

    def _back_from_duels(self, room: Room, now: float) -> list:
        """Duellists back on the field from the Club DUEL_BACK_SECONDS ago: their game held now, under
        the pause's recap (_race_message)."""
        back = [name for name, at in room.leaving.items() if not room.race.holding or (at is not None and now - at >= DUEL_BACK_SECONDS)]  # (the race on again: forgotten)
        for name in back:
            del room.leaving[name]
        return [(p.id, self._race_message(room, p)) for p in room.players.values() if p.name in back]

    def _duel_at_pause(self, room: Room) -> list:
        """The race waiting (an episode's end, the organiser's pause) and no duel on: the first one
        chosen while the episode ran, on (duel_action)."""
        if room.race.state == race_mod.RUNNING or any(d.fighting for d in room.duels):
            return []
        duel = next((d for d in room.duels if d.later), None)
        if duel is None:
            return []
        try:
            return self.duel_action(room.code, {"id": duel.id, "action": "start"})[1]
        except RaceError as e:  # (a duellist gone meanwhile: that duel dropped, the next one's turn)
            room.duels.remove(duel)
            room.note(duel.by, "⚔ Duel de %s contre %s annulé : %s" % (duel.by, duel.rival, e), "wheel")
            return self._duel_at_pause(room)

    def tick(self) -> list:
        """Episodes that run out, and every few seconds the time left, for the games' timers."""
        out = []
        now = self.clock()
        sync = now - self._last_sync >= RACE_SYNC_SECONDS
        if sync:
            self._last_sync = now
        step, self._last_tick = now - self._last_tick, now
        if now - self._last_ping >= PING_SECONDS:
            self._last_ping = now
            out += self._pings(now)
        for room in self.rooms.values():
            self._give_time(room, step)
            self._trail(room)
            ended = room.race.tick()
            if ended and room.rules["recap"]:
                self._recap(room)
            if ended and room.rules["duel_pause"]:
                out += self._duel_at_pause(room)  # (first: its duellists' games play on at once, the recap after the duel)
            if ended or (sync and room.players):
                out += [(p.id, self._race_message(room, p)) for p in room.players.values()]
            if ended and room.rules["wheel"]:
                for p in list(room.players.values()):  # (every player's at once, each their own result)
                    out += self.wheel(room.code, p.name)[1]
            if room.players:  # (an empty room's potato, chests... wait for its players: join)
                out += self._tick_plays(room, step, now, ended)
            out += self._back_from_duels(room, now)
            out += self._event_tick(room)  # (the Mad episode changes, for the pages too, with no one there)
            out += self._leash(room, now)
            out += self._redo_ends(room, now)
            out += self._unpaired(room)
            out += self._compass(room)
            out += underway.messages(room)
        return out + self._deliver(now)

    def _pings(self, now: float) -> list:
        """Each game's ping to the relay, timed here: a "ping" every PING_SECONDS that the game answers
        at once (its "pong": Hub.pong), and its room's last ones, "id:name:ms" each between | signs, that
        it draws at the bottom right (multiplayer.h, DrawPings). Only to the games that say they answer
        (their caps' "ping")."""
        out, n = [], int(now * 1000) & 0x7FFFFFFF
        for room in self.rooms.values():
            line = "|".join("%d:%s:%d" % (p.id, p.name, p.ping) for p in room.players.values() if p.ping is not None)
            for p in room.players.values():
                if p.caps and "ping" in p.caps:
                    out += [(p.id, {"t": "ping", "n": n}), (p.id, {"t": "pings", "rows": line})]
        return out

    def pong(self, player: Player, msg: dict) -> None:
        """A game's answer to the relay's ping (Hub._pings): the time there and back."""
        n = msg.get("n")
        if type(n) is not int or not 0 <= n <= 0x7FFFFFFF:
            raise ProtocolError("bad pong")
        ms = (int(self.clock() * 1000) - n) & 0x7FFFFFFF
        if ms <= MAX_PING_MS:
            player.ping = ms

    def _compass(self, room: Room) -> list:
        """Each game's compass, when it changed (the Player page's, player.html): the players its game shows
        and the Soul-Link teammate, each "name:dx:dz:most" (tiles of the outdoors from where each was last
        outside; the leash's most for the teammate, else 0), between | signs. Only to the games that say they
        draw it (their caps' "compass")."""
        mates = {p.name: (q, room.rules.get("leash", 0)) for _, a, b in self._leash_pairs(room) for p, q in ((a, b), (b, a))}
        out = []
        for p in room.players.values():
            if not p.caps or "compass" not in p.caps:
                continue
            mate, most = mates.get(p.name, (None, 0))
            rows = ["%s:%d:%d:%d" % (q.name, q.outdoor[0] - p.outdoor[0], q.outdoor[1] - p.outdoor[1], most if q is mate else 0)
                    for q in room.players.values()
                    if q is not p and p.outdoor and q.outdoor and (q is mate or self._sees(room, p, q))]
            line = "|".join(rows)
            if line != p.compass:
                p.compass = line
                out.append((p.id, {"t": "compass", "rows": line}))
        return out

    @staticmethod
    def _apart(a: Player, b: Player) -> int | None:
        """How far apart two players are, in tiles of the outdoors (from where each was last outside,
        so indoors too): the larger of the two axes; None while either has not been outdoors."""
        if not a.outdoor or not b.outdoor:
            return None
        return max(abs(a.outdoor[0] - b.outdoor[0]), abs(a.outdoor[1] - b.outdoor[1]))

    def _leash_pairs(self, room: Room) -> list:
        """The Soul-Link's teams of two whose players are both here: (team, player, player)."""
        if room.rules["mode"] not in rules_mod.SOULLINK or room.rules["format"] != "2v2" or not room.rules.get("leash"):
            return []
        by_name = {p.name: p for p in room.players.values()}
        return [(t, by_name[names[0]], by_name[names[1]]) for t, names in room.rules["teams"].items()
                if len(names) == 2 and all(n in by_name for n in names)]

    def _leash(self, room: Room, now: float) -> list:
        """The Soul-Link's leash, while an episode runs: teammates further apart than the rules'
        leash, the more advanced one (in a tie, the one who moved last) frozen a few seconds, again and
        again until the other comes near (even if they do not see each other); told as they near it."""
        if room.race.state != race_mod.RUNNING or now - room.leash_checked < LEASH_CHECK_SECONDS:
            return []
        room.leash_checked = now
        out, limit = [], room.rules.get("leash", 0)
        for team, a, b in self._leash_pairs(room):
            apart = self._apart(a, b)
            if apart is None:
                continue
            was = room.leash.get(team, "ok")
            now_is = "far" if apart > limit else "warn" if apart > limit * LEASH_WARN else "ok"
            room.leash[team] = now_is
            if now_is == "far":
                ahead = max((a, b), key=lambda p: (self._advance(p), p.updated))
                mate = b if ahead is a else a
                if was != "far":
                    room.note(ahead.name, "⛓ Soul-Link : %s trop loin de %s (%d cases, %d au plus) : gelé jusqu'à son retour"
                              % (ahead.name, mate.name, apart, limit), "rule")
                freeze = self._effects(ahead, {"kind": "freeze", "secs": LEASH_FREEZE_SECONDS, "hud": overlay_text("SOUL-LINK : TROP LOIN DE " + mate.name),
                                               "hint": "ATTENDS-LE : %d CASES" % apart})
                if was == "far":  # (sent again: the room's log has it once)
                    self._quiet.update(m["id"] for _, m in freeze if m["t"] == "effect")
                out += freeze
                if was != "far":
                    out += self._effects(mate, {"kind": "note", "hud": overlay_text("SOUL-LINK : %s T ATTEND" % ahead.name),
                                                "hint": "RAPPROCHE-TOI : %d CASES" % apart})
            elif now_is == "warn" and was == "ok":
                for p, other in ((a, b), (b, a)):
                    out += self._effects(p, {"kind": "note", "hud": overlay_text("SOUL-LINK : TU T ELOIGNES DE " + other.name),
                                             "hint": "%d CASES SUR %d" % (apart, limit)})
            elif now_is == "ok" and was == "far":
                room.note(a.name, "⛓ Soul-Link : %s et %s de nouveau ensemble" % (a.name, b.name), "rule")
        return out

    def _unpaired(self, room: Room) -> list:
        """The Soul-Link's pairs split between a party and a box (Tracker.unpaired): one left so for
        UNPAIRED_SECONDS of the episode (a pause does not count), both teammates told once, with the
        two Pokemon and what to do; the pages show it until it is put right."""
        if room.rules["mode"] not in rules_mod.SOULLINK or room.rules["format"] != "2v2":
            room.unpaired, room.unpaired_told = {}, {}
            return []
        by_name = {p.name: p for p in room.players.values()}
        found = {}
        for names in room.rules["teams"].values():
            if len(names) == 2 and all(n in by_name for n in names):
                for u in room.tracker.unpaired(room.rules, names, {n: by_name[n].party for n in names}):
                    found[(u["player"], u["pid"], u["mate"], u["mate_pid"])] = u
        now = room.race.elapsed()
        room.unpaired = {k: room.unpaired.get(k, now) for k in found}
        room.unpaired_told = {k: u for k, u in room.unpaired_told.items() if k in found}
        out = []
        for key, since in room.unpaired.items():
            if key in room.unpaired_told or now - since < UNPAIRED_SECONDS:
                continue
            u = room.unpaired_told[key] = found[key]
            mine, theirs = rules_mod.species_name(u["species"]), rules_mod.species_name(u["mate_species"])
            room.note(u["player"], "⛓ Soul-Link : %s de %s est dans son équipe, son lié %s de %s au PC depuis une minute : à %s "
                      "de le prendre, ou à %s de ranger %s" % (mine, u["player"], theirs, u["mate"], u["mate"], u["player"], mine), "rule")
            out += self._effects(by_name[u["player"]], {
                "kind": "note", "hud": overlay_text("SOUL-LINK : %s DE %s N EST PAS DANS SON EQUIPE" % (theirs, u["mate"])),
                "hint": overlay_text("%s DOIT LE PRENDRE AU PC, OU RANGE TON %s" % (u["mate"], mine))})
            out += self._effects(by_name[u["mate"]], {
                "kind": "note", "hud": overlay_text("SOUL-LINK : TON %s EST AU PC" % theirs),
                "hint": overlay_text("%s DE %s EST DANS SON EQUIPE : PRENDS-LE, OU %s LE RANGE" % (mine, u["player"], u["player"]))})
        return out

    @staticmethod
    def _give_time(room: Room, seconds: float) -> None:
        """The time the race lets its players play (playtime.py): all of them while an episode
        runs, the duellists alone in a duel's battle mode. (Those away too: a game that lost the
        relay plays on for a few seconds, and one played without it during the episode is not
        playing outside the race.) At the game's speed, the mutator's (game seconds), in the bug pause
        too; x1 for the games a duel named slows (multiplayer.h RaceSpeed): its duellists', and every
        game's in a bug pause, where every game is told of it (_race_message)."""
        if not room.rules["locks"]:
            return
        duel = next((d for d in room.duels if d.fighting), None) if room.rules["duel_pause"] else None
        for name in {p.name for p in room.players.values()} | set(room.watch.players):
            if duel and (room.race.bug or name in (duel.by, duel.against)):
                room.watch.give(name, seconds)
            elif room.race.bug or room.race.state == race_mod.RUNNING:
                room.watch.give(name, seconds * room.rules["speed"])

    def update(self, player: Player, state: dict) -> list:
        room = self.rooms.get(player.room)
        if state.get("field") == 1 and player.state.get("field") == 0 and room and any(room.tracker.redo.get(player.name, {}).values()):
            player.redo_at = self.clock() + strategy.REDO_WAIT  # (a battle over: its catch seen in the party first)
        elif state.get("field") == 0:
            player.redo_at = 0.0  # (a wild battle's first fade leaves the field a frame or two: judged only once it is really over)
        before ={k: player.state.get(k) for k in ("money", "map", "x", "z", "badges", "progress", "dex")}
        player.state.update(state)
        player.updated = time.time()
        room = self.rooms[player.room]
        self._bingo_moved(room, player, before)
        over = self._camp_seen(room, player, state)  # (a blank save, or a lost game back: camps.py)
        if "playtime" in state:
            room.watch.seen(player.name, state["playtime"], room.rules["locks"] and room.race.state != race_mod.IDLE)
        msg = player.peer_message(room)
        # To the games that may see this player (rules.sees); one that no longer may forgets them.
        out = over + self._catch_here(room, player) + self._hatch(room, player) + self._offer_stone(room, player, before)
        if player.name in room.leaving and room.leaving[player.name] is None and state.get("field") == 1:
            room.leaving[player.name] = self.clock()  # (back from the duel: the pause soon, _back_from_duels)
        for other in room.players.values():
            if other is player:
                continue
            if self._sees(room, other, player):
                other.shown.add(player.id)
                out.append((other.id, msg))
            elif player.id in other.shown:
                other.shown.discard(player.id)
                out.append((other.id, {"t": "left", "id": player.id}))
        st = player.state
        if st.get("mx") == 0 and "x" in st and "z" in st:
            player.outdoor = (st["x"], st["z"])
            # An event tile, only while the episode runs (not in a pause, not before the start).
            if room.race.state == race_mod.RUNNING and room.rules["events"]:
                odds = self._event_tile_odds(room, self._odds(room, player, self.tile_odds))  # (their own; the Minefield's maluses)
                tile = room.events.step(st["x"], st["z"], player.name, self.rng, odds, st.get("badges"),
                                        games.badges(player.game))
                if tile is not None:
                    room.note(player.name, "Case événement : " + tile.effect["label"], "event", tile.effect.get("info", ""))
                    out += self._effects(player, {**tile.effect, "src": "CASE RATTRAPAGE (TU ES DERRIERE)" if tile.bonus else "CASE EVENEMENT"})
        if "league" in state:
            out += self._finish_line(room, player, state["league"])
        # (An arrived player has done the whole story, whatever their game says once restarted:
        # Black and White count the Hall of Fame of their own run only, mp_gen5.h.)
        if "progress" in player.state and any(f["name"] == player.name for f in room.finish):
            player.state["progress"] = 100
        return out

    def _finish_line(self, room: Room, player: Player, league: int) -> list:
        """The Hall of Fame entered: the game's flag going from 0 to 1 in a race (a save that had it
        already is no arrival). The player's place in the room's log, and a word in every game."""
        before, room.league[player.name] = room.league.get(player.name), league
        if not (league and before == 0 and room.race.state != race_mod.IDLE) or any(f["name"] == player.name for f in room.finish):
            return []
        room.finish.append({"name": player.name, "ep": room.race.episode, "at": round(room.race.elapsed())})
        team = next((t for t, names in room.rules["teams"].items() if player.name in names), None) if room.rules["format"] == "2v2" else None
        if team:
            return self._team_finish(room, player, team)
        place = len(room.finish)
        nth = "1ER" if place == 1 else "%dE" % place
        room.note(player.name, "🏆 %s entre au Panthéon : vainqueur de la course !" % player.name
                  if place == 1 else "🏁 %s entre au Panthéon : %de" % (player.name, place), "finish", everyone=True)
        out = []
        for p in room.players.values():
            hud = "BONUS : PANTHEON ! " + ("1ER DE LA COURSE" if place == 1 else nth) if p is player else "COURSE : %s %s AU PANTHEON" % (player.name, nth)
            out += self._effects(p, {"kind": "note", "hud": hud})
        return out

    def _team_finish(self, room: Room, player: Player, team: str) -> list:
        """In 2v2, a team reaches the finish line with the last of its players: the first team whose
        players are all in wins the race. Until then, each one in is only on their way."""
        teams, arrived = room.rules["teams"], {f["name"] for f in room.finish}
        complete = [t for t, names in teams.items() if names and set(names) <= arrived]
        mates = teams[team]
        if team not in complete:
            waiting = [n for n in mates if n not in arrived]
            room.note(player.name, "🏁 %s entre au Panthéon pour l'équipe %s : elle attend %s" % (player.name, team, " et ".join(waiting)), "finish", everyone=True)
            huds = [(p, "BONUS : PANTHEON ! ATTENDS TON EQUIPE" if p is player else
                     "COURSE : %s AU PANTHEON, A TOI !" % player.name if p.name in mates else
                     "COURSE : %s AU PANTHEON (EQUIPE %s)" % (player.name, team)) for p in room.players.values()]
        else:
            place = len(complete)  # (this team the last one complete, as it only just is)
            nth = "1ER" if place == 1 else "%dE" % place
            room.note(player.name, ("🏆 L'équipe %s gagne la course : %s au Panthéon !" if place == 1 else "🏁 L'équipe %s finit " + str(place) + "e : %s au Panthéon")
                      % (team, " et ".join(mates)), "finish", everyone=True)
            huds = [(p, ("BONUS : TON EQUIPE GAGNE LA COURSE !" if place == 1 else "COURSE : TON EQUIPE FINIT %s" % nth) if p.name in mates else
                     "COURSE : EQUIPE %s %s AU PANTHEON" % (team, nth)) for p in room.players.values()]
        return [m for p, hud in huds for m in self._effects(p, {"kind": "note", "hud": hud})]

    @staticmethod
    def _mark(room: Room, player: Player) -> tuple:
        """Where a player stands, for an episode's recap: badges, best level, deaths."""
        return (player.state.get("badges", 0), max((m[1] for m in player.party if not m[5]), default=0), len(room.tracker.dead(player.name)))

    @staticmethod
    def _trail(room: Room) -> None:
        """Every TRAIL_SECONDS of an episode, where its players are outdoors (inside, their last tile
        outdoors), for its timelapse on the organiser's map once it is over (admin.html, playLapse).
        The episode's only: the next one starts it again."""
        race = room.race
        if race.state != race_mod.RUNNING:
            return
        at = race.duration - race.left()
        if room.trail and room.trail[0][0] != race.episode:
            room.trail = []
        if room.trail and at - room.trail[-1][1] < TRAIL_SECONDS:
            return
        spots = [[p.name, *p.outdoor] for p in room.players.values() if p.outdoor]
        if spots:
            room.trail.append([race.episode, round(at), spots])

    @staticmethod
    def _recap_for(room: Room) -> str:
        """The ended episode's recap for the games' pause (frontend/multiplayer.h, RecapBanner): what
        mattered in it, then each one's bilan, in the overlay's font, between | signs; RECAP_LINES
        at most (the rest is on the player pages' history)."""
        lines = list(dict.fromkeys(  # (a line told twice, once)
            " ".join(overlay_text(t).replace("'", " ").replace("|", " ").replace(", ", " / ").replace(" ;", " /").split())[:150]
            for ep, t in room.recap_lines if ep == room.race.episode))
        bilans = [line for line in lines if line.startswith("BILAN")]
        events = [line for line in lines if line and not line.startswith("BILAN")]
        room_for = max(1, RECAP_LINES - len(bilans))
        if len(events) > room_for:
            events = events[:room_for - 1] + ["... ET %d AUTRES : HISTORIQUE DE TA PAGE JOUEUR" % (len(events) - room_for + 1)]
        return "|".join(events + bilans)[:RECAP_CHARS]

    def _recap(self, room: Room) -> None:
        """An episode over: what each player did in it, in the room's log."""
        for p in room.players.values():
            was = room.marks.get(p.name)
            if was is None:
                continue
            badges, best, dead = self._mark(room, p)
            bits = ["%d badge%s (%+d)" % (badges, "s" if badges > 1 else "", badges - was[0]), "niveau max %d (%+d)" % (best, best - was[1])]
            if dead > was[2]:
                bits.append("%d mort%s" % (dead - was[2], "s" if dead - was[2] > 1 else ""))
            room.note(p.name, "Bilan de l'épisode %d : %s" % (room.race.episode, ", ".join(bits)), "recap")

    @staticmethod
    def _sees(room: Room, viewer: Player, target: Player) -> bool:
        forced = episodes.Episodes._event_sees(room)  # (the Bright day, the Dark night)
        if forced is not None:
            return forced
        return rules_mod.sees(room.rules, room.vision, room.race.elapsed(), viewer.name, target.name)

    @staticmethod
    def _set_teams(room: Room, teams: dict) -> None:
        """The room's teams changed by the relay itself (a player gone or back): its rules made anew,
        not those the organiser saved (a room emptied before its race and made again has theirs)."""
        room.rules = {**room.rules, "teams": teams}

    def _team_away(self, room: Room, name: str) -> None:
        """A player gone out of their team (the organiser's list then shows who is here), which they
        get back on their return (_team_back). While away, their Soul-Link links wait."""
        team = next((t for t, names in room.rules["teams"].items() if name in names), None)
        if team is None:
            return
        room.away[name] = team
        self._set_teams(room, {t: [n for n in names if n != name] for t, names in room.rules["teams"].items()})
        room.note(name, "%s parti : sorti de l'équipe %s, il la retrouve en revenant" % (name, team), "rule")

    def _team_back(self, room: Room, name: str) -> None:
        """A player back in the team they left (_team_away), unless the organiser put them in one
        meanwhile, or their place was taken (2v2: two at most)."""
        team, teams = room.away.pop(name, None), room.rules["teams"]
        if team is None or any(name in names for names in teams.values()):
            return
        if room.rules["format"] == "2v2" and len(teams.get(team, [])) >= 2:
            room.note(name, "%s revenu, mais l'équipe %s est pleine : à remettre à la main" % (name, team), "rule")
            return
        self._set_teams(room, {**teams, team: [*teams.get(team, []), name]})
        room.note(name, "%s revenu dans l'équipe %s" % (name, team), "rule")

    def leave(self, player: Player) -> list:
        room = self.rooms.get(player.room)
        if room is None or room.players.pop(player.id, None) is None:
            return []
        self._team_away(room, player.name)
        if not room.players:
            # (A race under way is kept: players who drop come back to the same episode.)
            if room.race.state == race_mod.IDLE:
                del self.rooms[player.room]
            room.empty_since = self.clock()
            return []
        return [(pid, {"t": "left", "id": player.id}) for pid in room.players]

    def snapshot(self) -> dict:
        return {
            "rooms": [
                {
                    "code": r.code,
                    "game": r.game,
                    "family": games.family_key(r.game) if r.game else None,  # (its pair: games.public's)
                    # (What its games all can do, and so the options its pages show: games.can.)
                    "has": sorted(self._has(r)),
                    "can": games.can(self._has(r), r.game),
                    "cant": self._cant(r),  # (the wheel's slots none of its games can do)
                    "rules_off": sorted(self._rules_off(r)),  # (and those its rules leave with nothing to do)
                    "race": r.race.snapshot(),
                    "players": [
                        {"id": p.id, "name": p.name, "game": p.game, "updated": round(p.updated, 1), **p.state,
                         **({"ox": p.outdoor[0], "oz": p.outdoor[1]} if p.outdoor else {}), "party": p.party,
                         "dead": r.tracker.dead(p.name),
                         "shield": p.name in r.shields,
                         "mirror": p.name in r.mirrors,
                         # (Their chance of a bonus at the wheel now, in percent, after their gap in the story.)
                         "bonus_chance": self._bonus_chance(r, p),
                         # (Their own odds, slot by slot: what their page shows, to read only.)
                         "odds": [round(w, 3) for w in self._odds(r, p)],
                         # (The slots their game cannot do at all, so never on their wheel: a game to update, often.)
                         "cant": sorted(self._never(p)),
                         # (And the parts of the race their game cannot do: games.FEATURES.)
                         "lacks": sorted(games.FEATURES - (p.has if p.has is not None else games.has(p.game))),
                         # (For the organiser only: the HTTP side takes it out for the others.)
                         "watch": r.watch.report(p.name),
                         # (Who sees whom: what is left of each, in seconds of the race.)
                         "vision": {k: round(until - r.race.elapsed()) for k, until in r.vision.get(p.name, {}).items()
                                    if until > r.race.elapsed()},
                         # (Whom their game shows, so that their page's map shows no more: rules.sees.)
                         "sees": [q.name for q in r.players.values() if q is not p and self._sees(r, p, q)],
                         # (Until the organiser picks one: the boy's or the girl's, as the player plays.)
                         "icon": r.icons.get(p.name, p.state.get("gender", 0) & 1),
                         # (Their colour for the race, the same in the games: Hub._give_colour.)
                         "colour": r.colours.get(p.name, 0)}
                        for p in r.players.values()
                    ],
                    "events": [t.public() for t in r.events.tiles],
                    "rules": r.rules,
                    "duels": [d.public() for d in r.duels],
                    "plays": self._plays_public(r),
                    "odds": self._odds(r),
                    "matrix": r.matrix,
                    "log": r.log[-15:],  # (the organiser's: its whole journal by /journal, when log_key says it changed)
                    "log_key": "%d:%s" % (len(r.log), r.log[-1]["at"] if r.log else 0),
                    # (The ended episode's timelapse, for the organiser's map in its pause: Hub._trail.)
                    "trail": [s[1:] for s in r.trail if s[0] == r.race.episode] if r.race.state == race_mod.OVER else [],
                    "history": r.history,  # (each player's: /state sends a page its own player's only)
                    "finish": r.finish,
                    "over": r.over,  # (the camps in GAME OVER: camps.py)
                    # (The Soul-Link's pairs, by team: the player page shows its own.)
                    "links": {t: r.tracker.pairs(r.rules, r.rules["teams"][t]) for t in ("A", "B")}
                             if r.rules["mode"] in rules_mod.SOULLINK and r.rules["format"] == "2v2" else {},
                    # (Its pairs split between a party and a box for a minute: Hub._unpaired.)
                    "unpaired": list(r.unpaired_told.values()),
                    "spins": r.spins[-8:],
                    # (The episode's random event, and those its games all do: episodes.py.)
                    "event": self.event_public(r),
                    # (The lasting maluses under way, for the organiser to take back: Hub.stop.)
                    "maluses": [{"id": m["id"], "player": m["player"], "label": m["label"], "left": round(m["until"] - r.race.elapsed())}
                                for m in r.maluses if m["until"] > r.race.elapsed()],
                    "events_possible": self.events_possible(r),
                    "events_off": self.events_off(r),  # (and why the others cannot come)
                    # (The Soul-Link's leash: each teammate's distance to the other, in tiles, and the most.)
                    "leash": {p.name: {"mate": q.name, "apart": self._apart(p, q), "max": r.rules.get("leash", 0)}
                              for _, a, b in self._leash_pairs(r) for p, q in ((a, b), (b, a))},
                }
                for r in self.rooms.values()
            ],
            # (The pairs of versions, for the pages: their names, badges, finish and regions.)
            "games": games.public(),
            # (What the wheels show: every effect, with its weight.)
            "wheel": {**fx.wheel_info(), "odds": self.odds, "secs": WHEEL_SECONDS},
            # (The event tiles' own odds, on the wheel's slots.)
            "tiles": {"odds": self.tile_odds},
            # (And a mission's prize's, on the wheel's bonuses.)
            "missions": {"odds": self.mission_odds},
            # (Each pair's rare Pokemon, for the organiser's page.)
            "rares": {k: self.rares_of(k) for k in games.FAMILIES},
            # (The random events, for the organiser's page: episodes.py.)
            "random_events": episodes.public(),
        }

    def preview(self, family: str) -> dict:
        """A room of a pair as it is once a game of it joins, with no game launched: what the pages
        show of that game (their ?jeu=). Its player's game does what this repository's build of the
        pair does (games.Family: has, kinds); its wheel has the organiser's weights."""
        fam = games.FAMILIES[family]
        hub = Hub(self.max_players, self.minutes, self.clock, random.Random(0), self.walkable, self.roms, self.grids)
        hub.odds, hub.tile_odds, hub.mission_odds = self.odds, self.tile_odds, self.mission_odds
        you, _ = hub.join(PREVIEW_ROOM, PREVIEW_PLAYER, fam.key)
        you.caps, you.has = set(fam.kinds), set(fam.has)
        return {**hub.snapshot()["rooms"][0], "preview": True}

    def saved(self) -> dict:
        """The rooms as they stand, for the relay's file (RelayServer.save_rooms): all of each but
        who is connected and the wheels still turning, with the hub's clock for the strategy's times."""
        return {"clock": self.clock(), "rooms": [
            {**{f.name: keep.kept(getattr(r, f.name)) for f in dataclasses.fields(r) if f.name not in ROOM_NOT_KEPT},
             "race": {"minutes": r.race.duration / 60, "ep": r.race.episode, "left": r.race.left()},
             "watch": keep.kept(r.watch.players)}
            for r in self.rooms.values()]}

    def restore(self, saved: dict) -> list:
        """The rooms of saved() again, after a restart. An episode that ran waits paused for the
        organiser to start it again, and the hub's clock goes on from the saved one, so that the
        strategy's times (a chest's, an auction's) go on where they were. Returns the rooms that
        could not be restored, in words."""
        base, offset = self.clock, float(saved["clock"]) - self.clock()
        self.clock = lambda: base() + offset
        self._last_sync = self._last_tick = self.clock()
        names = {f.name for f in dataclasses.fields(Room)} - set(ROOM_NOT_KEPT)
        bad = []
        for data in saved["rooms"]:
            try:
                race = Race(data["race"]["minutes"], self.clock)
                if data["race"]["ep"]:
                    race.set_position(data["race"]["ep"], data["race"]["left"])
                room = Room(race=race, **{k: keep.restored(v, KEPT_CLASSES) for k, v in data.items() if k in names})
                room.watch.players = keep.restored(data["watch"], KEPT_CLASSES)
                if not isinstance(room.code, str) or not ROOM_RE.match(room.code):
                    raise ValueError("not a room's code")
                # (The rules file is written at once, this one every few seconds: its rules win.)
                room.rules = rules_mod.check(self.saved_rules.get(room.code, room.rules))
                room.empty_since = self.clock()  # (no one is back yet)
                self.rooms[room.code] = room
            except (KeyError, TypeError, ValueError, AttributeError, RaceError) as e:
                bad.append("room %s: %s" % (data.get("code") if isinstance(data, dict) else "?", e))
        self._next_duel = max([self._next_duel] + [d.id + 1 for r in self.rooms.values() for d in r.duels])
        return bad


class RateLimit:
    def __init__(self, per_second: int):
        self.per_second = per_second
        self.window = int(time.monotonic())
        self.count = 0

    def allow(self) -> bool:
        now = int(time.monotonic())
        if now != self.window:
            self.window, self.count = now, 0
        self.count += 1
        return self.count <= self.per_second


class PasswordGate:
    """The relay's password, if it has one, and the addresses that keep getting it wrong."""

    def __init__(self, password: str | None):
        self.password = password or None
        self.failures: dict[str, list[float]] = {}  # address -> times of its wrong passwords

    def check(self, address: str, key, now: float | None = None) -> None:
        if self.password is None:
            return
        now = time.monotonic() if now is None else now
        recent = [t for t in self.failures.get(address, []) if now - t < BAD_PASSWORD_WINDOW]
        if len(recent) >= MAX_BAD_PASSWORDS:
            self.failures[address] = recent
            raise ProtocolError("too many wrong passwords, wait a minute")
        # (Compared in constant time, so the answer's timing says nothing about the password.)
        given = key.encode() if isinstance(key, str) else b""
        if not hmac.compare_digest(given, self.password.encode()):
            self.failures[address] = recent + [now]
            raise ProtocolError("wrong password")
        self.failures.pop(address, None)


class RelayServer:
    def __init__(self, hub: Hub | None = None, web_dir: Path | None = None, password: str | None = None,
                 admin_key: str | None = None, odds_file: Path | None = None, rules_file: Path | None = None,
                 rooms_file: Path | None = None):
        self.hub = hub or Hub()
        self.web_dir = web_dir or Path(__file__).with_name("web")
        self.gate = PasswordGate(password)
        self.organiser = organiser.Organiser(admin_key)  # who may open /admin and run the race
        self.players = organiser.Players()               # who is signed in on their own page (/joueur)
        self.writers: dict[int, asyncio.StreamWriter] = {}
        self.connections = 0
        self.odds_file = odds_file
        self.load_odds()
        self.rules_file = rules_file
        self.load_rules()
        self.rooms_file = rooms_file
        self._save_error = ""
        self._rooms_stuck = False  # (a file neither read nor put aside: never written over)
        self.load_rooms()

    def load_rooms(self) -> None:
        """The rooms as the relay left them, until the organiser finishes their game (Hub.restore).
        A file that cannot be read is put aside (rooms.bad1.json, then bad2...), not written over."""
        if self.rooms_file is None:
            return
        try:
            bad = self.hub.restore(json.loads(self.rooms_file.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as e:
            bad = [str(e)]
        if bad:
            n = 1
            while (aside := self.rooms_file.with_name(f"{self.rooms_file.stem}.bad{n}.json")).exists():
                n += 1
            try:
                self.rooms_file.replace(aside)
                where = f"put aside as {aside.name}"
            except OSError as e:
                self._rooms_stuck = True
                where = f"it cannot be put aside ({e}), so the relay will not write it until it is restarted"
            print(f"[pokerace] {self.rooms_file.name}: {'; '.join(bad)} ({where}: those rooms start afresh)", flush=True)
        if self.hub.rooms:
            print(f"[pokerace] the games as they were: {', '.join(sorted(self.hub.rooms))} "
                  "(an episode that ran waits for the organiser to start it again)", flush=True)

    def save_rooms(self) -> None:
        """The rooms written to the relay's file, for after a restart: every few seconds
        (run_clock) and after each request of the pages."""
        if self.rooms_file is None or self._rooms_stuck:
            return
        try:
            tmp = self.rooms_file.with_suffix(".new")
            tmp.write_text(json.dumps(self.hub.saved()), encoding="utf-8")
            tmp.replace(self.rooms_file)
            self._save_error = ""
        except Exception as e:  # (said, and the race goes on: its clock calls this)
            if str(e) != self._save_error:  # (said once, not every few seconds; the race goes on)
                print(f"[pokerace] {self.rooms_file.name} cannot be written ({e}): a restart would lose the games' "
                      "progress since", flush=True)
            self._save_error = str(e)

    def load_odds(self) -> None:
        """The organiser's odds saved last time, if any and if they still fit the wheel's slots."""
        if self.odds_file is None:
            return
        try:
            saved = json.loads(self.odds_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            print(f"[pokerace] {self.odds_file.name} cannot be read ({e}): the wheel's odds as they come", flush=True)
            return
        for key, setter, what, default in (("wheel", self.hub.set_odds, "the wheel's", fx.default_odds()),
                                           ("tiles", self.hub.set_tile_odds, "the event tiles'", fx.default_odds()),
                                           ("missions", self.hub.set_mission_odds, "the missions'", fx.default_mission_odds())):
            odds = saved.get(key) if isinstance(saved, dict) else None
            if odds is None and key != "wheel":
                continue  # (a file of before: these odds as they come)
            if isinstance(odds, list) and len(odds) < len(fx.SLOTS):
                odds = odds + default[len(odds):]  # (slots added since, at the end: as they come)
            try:
                setter(odds)
            except RaceError as e:
                # (The two wheels' odds of before, among others: their slots are not the one wheel's.)
                print(f"[pokerace] {self.odds_file.name}: {e} ({what} odds as they come)", flush=True)
        rares = saved.get("rares") if isinstance(saved, dict) else None
        for family, species in (rares.items() if isinstance(rares, dict) else ()):
            try:
                self.hub.set_rares(family, species)
            except RaceError as e:
                print(f"[pokerace] {self.odds_file.name}: {e} ({family}'s rare Pokemon as they come)", flush=True)

    def odds_request(self, body: dict) -> list:
        """/api/odds: {weights} for the wheel's slots, or {reset: true} for the odds as they come;
        with {"target": "tiles"}, the event tiles' own, with {"target": "missions"}, a mission's prize's."""
        target = body.get("target") if body.get("target") in ("tiles", "missions") else "wheel"
        attr, setter, default = {"wheel": ("odds", self.hub.set_odds, fx.default_odds),
                                 "tiles": ("tile_odds", self.hub.set_tile_odds, fx.default_odds),
                                 "missions": ("mission_odds", self.hub.set_mission_odds, fx.default_mission_odds)}[target]
        if body.get("reset") is True:
            setattr(self.hub, attr, default())
        else:
            setter(body.get("weights"))
        self.save_odds()
        return getattr(self.hub, attr)

    def rares_request(self, body: dict) -> list:
        """/api/rares: {game, species} for a pair's rare Pokemon, or {game, reset: true} for its list
        as it comes. The organiser's alone, as every /api/ request."""
        species = None if body.get("reset") is True else body.get("species", [])
        chosen = self.hub.set_rares(body.get("game"), species)
        self.save_odds()
        return chosen

    def save_odds(self) -> None:
        """The organiser's odds and rare Pokemon, kept for the relay's next start (load_odds)."""
        if self.odds_file is None:
            return
        tmp = self.odds_file.with_suffix(".new")
        tmp.write_text(json.dumps({"wheel": self.hub.odds, "tiles": self.hub.tile_odds, "missions": self.hub.mission_odds,
                                   "rares": self.hub.rares}), encoding="utf-8")
        tmp.replace(self.odds_file)

    def load_rules(self) -> None:
        """The organiser's mutator for each room saved last time, for the room made again with its
        code; a room whose rules no longer pass rules.check plays the rules as they come."""
        if self.rules_file is None:
            return
        try:
            saved = json.loads(self.rules_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            print(f"[pokerace] {self.rules_file.name} cannot be read ({e}): the rooms' rules as they come", flush=True)
            return
        rooms = saved.get("rooms") if isinstance(saved, dict) else None
        if not isinstance(rooms, dict):
            print(f"[pokerace] {self.rules_file.name} has no rooms' rules: the rules as they come", flush=True)
            return
        for code, body in rooms.items():
            try:
                if not ROOM_RE.match(code) or not isinstance(body, dict):
                    raise ValueError("not a room's rules")
                self.hub.saved_rules[code] = rules_mod.check(body)
            except ValueError as e:
                print(f"[pokerace] {self.rules_file.name}, room {code}: {e} (the rules as they come)", flush=True)

    def rules_request(self, body: dict) -> dict:
        """/api/rules: the organiser's mutator for a room, kept for the room made again after a restart."""
        rules = self.hub.set_rules(body.get("room"), body)
        if self.rules_file is not None:
            tmp = self.rules_file.with_suffix(".new")
            tmp.write_text(json.dumps({"rooms": self.hub.saved_rules}), encoding="utf-8")
            tmp.replace(self.rules_file)
        return rules

    async def run_clock(self) -> None:
        saved, failed = time.monotonic(), ""
        while True:
            await asyncio.sleep(0.25)
            try:
                self._send(self.hub.tick())
            except Exception as e:
                # (Said once, and the clock goes on: a task that died would end no episode again.)
                if repr(e) != failed:
                    print(f"[pokerace] the race's clock failed:\n{traceback.format_exc()}", flush=True)
                failed = repr(e)
            if time.monotonic() - saved >= ROOMS_SAVE_SECONDS:
                saved = time.monotonic()
                self.save_rooms()

    @staticmethod
    def map_image(body: dict) -> dict:
        """The organiser's image of the official map: checked to be one, kept as maps/<GAME>.<ext>."""
        game3, kind, data = body.get("game"), body.get("type"), body.get("data")
        if not isinstance(game3, str) or not GAME3_RE.match(game3) or kind not in IMAGE_TYPES or not isinstance(data, str):
            raise RaceError("bad image")
        try:
            raw = base64.b64decode(data, validate=True)
        except (ValueError, binascii.Error):
            raise RaceError("bad image")
        magic, _ = IMAGE_TYPES[kind]
        if not raw.startswith(magic) or len(raw) > MAX_MAP_IMAGE:
            raise RaceError("not a %s image, or over 8 MB" % kind)
        OFFICIAL_DIR.mkdir(exist_ok=True)
        name = f"{game3}.{kind}"
        (OFFICIAL_DIR / name).write_bytes(raw)
        # (A new image starts uncalibrated: the old one's numbers do not fit it.)
        maps = official_maps()
        maps[game3] = {"image": name, "v": int(time.time()), "use": "image"}  # (theirs, now)
        tmp = OFFICIAL_DIR / "calibration.json.new"
        tmp.write_text(json.dumps(maps), encoding="utf-8")
        tmp.replace(OFFICIAL_DIR / "calibration.json")
        return {"image": name}

    def _games_of(self, room_code: str, name: str) -> list:
        """A player's games connected now (one, or a second while the first's connection closes)."""
        room = self.hub.rooms.get(room_code)
        return [p for p in (room.players.values() if room else []) if p.name == name]

    def _here(self, address: str) -> list:
        """The games connected from `address`, [room, name] each: a page there signs in as one of them
        only, so a friend cannot open another's page (their mission, their items). A device with no
        game (a phone) signs in as anyone of the room, as before."""
        return [[r.code, p.name] for r in self.hub.rooms.values() for p in r.players.values() if address and p.address == address]

    def player_api(self, path: str, body: dict, address: str, headers: dict) -> tuple[str, dict, str]:
        """A player's own page: sign in (their game's room and name, and the race's password as
        their games give it), sign out, and choose whom their wheel's duel is against. Returns the
        HTTP status, the JSON answer and any header to add (the session cookie)."""
        try:
            if path == "/player/login":
                room_code, name = (str(body.get(k, "")).strip().upper() for k in ("room", "name"))
                self.gate.check(address, body.get("password"))
                room = self.hub.rooms.get(room_code)
                if room is None or not any(p.name == name for p in room.players.values()):
                    raise RaceError("no such player in the room")
                mine = [n for r, n in self._here(address) if r == room_code]
                if mine and name not in mine:
                    raise RaceError("not your game")
                cookie = organiser.Players.session_cookie(self.players.sign_in(room_code, name))
                print(f"[pokerace] {name} signed in on their page from {address}", flush=True)
                return "200 OK", {"ok": True, "room": room_code, "name": name}, f"Set-Cookie: {cookie}\r\n"
            if path == "/player/logout":
                self.players.sign_out(headers)
                return "200 OK", {"ok": True}, f"Set-Cookie: {organiser.Players.session_cookie('')}\r\n"
            me = self.players.who(headers)
            if me is None:
                return "403 Forbidden", {"ok": False, "error": "not signed in"}, ""
            if path == "/player/play":
                out = self.hub.play(me[0], me[1], body)
                self._send(out)
                return "200 OK", {"ok": True}, ""
            if path == "/player/duel":
                room = self.hub.rooms.get(me[0])
                # (Their wheel's duel, not one the race imposes: the organiser starts those.)
                duel = next((d for d in (room.duels if room else []) if d.by == me[1] and not d.fighting and not d.rival), None)
                if duel is None:
                    raise RaceError("no duel of yours to start")
                answer, out = self.hub.duel_action(me[0], {"id": duel.id, "action": "start", "against": body.get("against")})
                self._send(out)
                return "200 OK", {"ok": True, "duel": answer}, ""
            if path == "/player/music":
                # (Their game's own settings, which it says back: the page shows what it then says.)
                music = check_music(body)
                games = self._games_of(*me)
                if not games:
                    raise RaceError("your game is not connected")
                if not any(p.music is not None for p in games):
                    raise RaceError("your game does not say its music: update it")
                self._send([(p.id, {"t": "music", **music}) for p in games if p.music is not None])
                return "200 OK", {"ok": True}, ""
            return "404 Not Found", {"ok": False, "error": "no such request"}, ""
        except (RaceError, ProtocolError) as e:
            return "400 Bad Request", {"ok": False, "error": str(e)}, ""

    @staticmethod
    def _journal_of(room: dict, name: str) -> set:
        """Whose journals a player's page gets (a room as the snapshot has it): theirs, and in a
        Soul-Link 2v2 their teammate's, which the page shows apart (player.html)."""
        rules = room["rules"]
        soullink = rules["mode"] in rules_mod.SOULLINK and rules["format"] == "2v2"
        return {name} | ({rules_mod.teammate(rules, name)} - {None} if soullink else set())

    def api(self, path: str, body: dict) -> tuple[str, dict]:
        """The organiser's requests: (HTTP status, JSON answer)."""
        try:
            if path == "/api/race":
                race, out = self.hub.race_action(body.get("room"), body.get("action"), body.get("minutes"),
                                                 body.get("episode"), body.get("left"))
                self._send(out)
                print(f"[pokerace] race {str(body.get('room')).upper()}: {body.get('action')} -> {race['state']}", flush=True)
                return "200 OK", {"ok": True, "race": race}
            if path == "/api/camp":  # (a camp's GAME OVER lifted, or its run started again: camps.py)
                answer, out = self.hub.camp_action(body.get("room"), body.get("camp"), body.get("action"))
                self._send(out)
                print(f"[pokerace] camp {' + '.join(answer['players'])}: {body.get('action')}", flush=True)
                return "200 OK", {"ok": True, **answer}
            if path == "/api/wheel":
                spin, out = self.hub.wheel(body.get("room"), body.get("player"), src="ROUE LANCEE PAR L ORGANISATION")
                self._send(out)
                print(f"[pokerace] wheel {spin['player']} ({spin['badges']} badges): {spin['label']}", flush=True)
                return "200 OK", {"ok": True, "spin": spin}
            if path == "/api/wheelstop":
                self._send(self.hub.wheel_stop(body.get("room"), body.get("player")))
                return "200 OK", {"ok": True}
            if path == "/api/effect":
                effect, out = self.hub.give(body.get("room"), body.get("player"), body.get("index"))
                self._send(out)
                return "200 OK", {"ok": True, "label": effect["label"]}
            if path == "/api/events":
                answer = self.hub.events_action(body.get("room"), body.get("action"), body)
                return "200 OK", {"ok": True, **answer}
            if path == "/api/randomevent":  # (one random event now: episodes.Episodes.force_event)
                self._send(self.hub.force_event(body.get("room"), body.get("event")))
                return "200 OK", {"ok": True}
            if path == "/api/stop":  # (an event or a malus under way taken back: Hub.stop)
                self._send(self.hub.stop(body.get("room"), body))
                return "200 OK", {"ok": True}
            if path == "/api/duel":
                duel, out = self.hub.duel_action(body.get("room"), body)
                self._send(out)
                return "200 OK", {"ok": True, "duel": duel}
            if path == "/api/rules":
                return "200 OK", {"ok": True, "rules": self.rules_request(body)}
            if path == "/api/odds":
                return "200 OK", {"ok": True, "odds": self.odds_request(body)}
            if path == "/api/rares":
                return "200 OK", {"ok": True, "species": self.rares_request(body)}
            if path == "/api/icon":
                self.hub.set_icon(body.get("room"), body.get("player"), body.get("icon"))
                return "200 OK", {"ok": True}
            if path == "/api/colour":
                self._send(self.hub.set_colour(body.get("room"), body.get("player"), body.get("colour")))
                return "200 OK", {"ok": True}
            if path == "/api/mapimage":
                return "200 OK", {"ok": True, **self.map_image(body)}
            if path == "/api/mapuse":
                # The organiser's own image, or the game's Town Map (shown_maps).
                game3, use = body.get("game"), body.get("use")
                if not isinstance(game3, str) or not GAME3_RE.match(game3) or use not in ("image", "rom"):
                    raise RaceError("bad choice")
                if use == "image" and not official_maps().get(game3, {}).get("image"):
                    raise RaceError("send the map's image first")
                save_official(game3, {"use": use})
                return "200 OK", {"ok": True}
            if path == "/api/mapcal":
                game3 = body.get("game")
                cal = {k: body.get(k) for k in ("ax", "bx", "az", "bz")}
                if not isinstance(game3, str) or not GAME3_RE.match(game3) or game3 not in official_maps():
                    raise RaceError("send the map's image first")
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e6 for v in cal.values()):
                    raise RaceError("bad calibration")
                save_official(game3, cal)
                return "200 OK", {"ok": True}
            return "404 Not Found", {"ok": False, "error": "no such request"}
        except (RaceError, ProtocolError) as e:
            return "400 Bad Request", {"ok": False, "error": str(e)}

    def _send(self, out: list) -> None:
        for pid, msg in out:
            w = self.writers.get(pid)
            if w is not None and not w.is_closing():
                w.write((json.dumps(msg, separators=(",", ":")) + "\n").encode())

    async def handle_game(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        if self.connections >= MAX_CONNECTIONS:
            writer.close()
            return
        self.connections += 1
        player = None
        try:
            line = await asyncio.wait_for(reader.readline(), HELLO_TIMEOUT)
            msg = parse_line(line.strip())
            if msg["t"] != "hello":
                raise ProtocolError("say hello first")
            self.gate.check(peer[0] if peer else "?", msg.get("key"))
            room, name, game = check_hello(msg)
            player, out = self.hub.join(room, name, game, check_build(msg))
            player.address = peer[0] if peer else ""
            self.writers[player.id] = writer
            print(f"[pokerace] {name} ({game}) joined {room} from {peer}", flush=True)
            self._send(out)
            limit = RateLimit(MAX_MESSAGES_PER_SECOND)
            while True:
                line = await reader.readline()
                if not line:
                    break
                if not limit.allow():
                    continue
                msg = parse_line(line.strip())
                if msg["t"] == "state":
                    self._send(self.hub.update(player, check_state(msg)))
                elif msg["t"] == "matrix":
                    self.hub.set_matrix(player, msg)
                elif msg["t"] == "party":
                    self._send(self.hub.set_party(player, msg))
                elif msg["t"] == "encounter":
                    self._send(self.hub.encounter(player, msg))
                elif msg["t"] == "caps":
                    player.caps, player.has, player.species = check_caps(msg), check_has(msg), check_species(msg)
                    self._send(self.hub.pal_pads(player.room, player))  # (the others' friend codes, now it says it takes them)
                    self._send(self.hub.owed_shinies(player))  # (a Soul-Link's owed shinies, the game started again)
                elif msg["t"] == "tms":
                    try:
                        player.tms = tms_mod.check(msg)
                    except tms_mod.BadTms:
                        raise ProtocolError("bad tms")
                elif msg["t"] == "wifi":
                    self._send(self.hub.set_wifi(player, msg))
                elif msg["t"] == "revived":
                    self.hub.revived(player)
                elif msg["t"] == "battle":
                    self.hub.bingo_battle(player, check_battle(msg))
                elif msg["t"] == "club":
                    self._send(self.hub.club_report(player, check_club(msg)))
                elif msg["t"] == "potion":
                    self.hub.bingo_potion(player)
                elif msg["t"] == "music":
                    player.music = {**check_music(msg), **check_song(msg, player.music)}
                elif msg["t"] == "effect_done":
                    self.hub.effect_done(player, msg)
                elif msg["t"] == "pong":
                    self.hub.pong(player, msg)
                elif msg["t"] == "bye":
                    break
                await writer.drain()
        except ProtocolError as e:
            writer.write((json.dumps({"t": "error", "msg": str(e)}) + "\n").encode())
            print(f"[pokerace] {peer}: {e}", flush=True)
        except (asyncio.TimeoutError, asyncio.LimitOverrunError, ValueError, OSError):
            pass  # (OSError: a link lost without closing, e.g. Windows' error 121 when Tailscale drops)
        finally:
            self.connections -= 1
            if player is not None:
                self.writers.pop(player.id, None)
                self._send(self.hub.leave(player))
                print(f"[pokerace] {player.name} left {player.room}", flush=True)
            try:
                writer.close()
            except Exception:
                pass

    async def handle_http(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        try:
            request = await asyncio.wait_for(reader.readline(), 5)
            parts = request.decode("latin-1").split()
            method = parts[0] if parts else "GET"
            path, _, query = (parts[1] if len(parts) >= 2 else "/").partition("?")
            headers = {}
            for _ in range(64):
                line = (await asyncio.wait_for(reader.readline(), 5)).decode("latin-1").strip()
                if not line:
                    break
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
            extra, address = "", peer[0] if peer else ""
            if method == "POST" and path == "/admin/login":
                # The organiser key typed in on another device: a session cookie (organiser.py).
                length = int(headers.get("content-length", "0") or 0)
                form = await asyncio.wait_for(reader.readexactly(length), 10) if 0 < length <= MAX_HTTP_BODY else b""
                outcome, token = self.organiser.sign_in(address, form)
                kind, body = "text/html; charset=utf-8", b""
                if token:
                    status, extra = "303 See Other", f"Location: /admin\r\nSet-Cookie: {organiser.Organiser.session_cookie(token)}\r\n"
                    print(f"[pokerace] organiser signed in from {address}", flush=True)
                elif outcome == "off":
                    status, body = "403 Forbidden", organiser.closed_page()
                else:
                    print(f"[pokerace] wrong organiser key from {address}", flush=True)
                    status, body = (("429 Too Many Requests", organiser.sign_in_page("Trop d'essais : réessaie dans 15 minutes."))
                                    if outcome == "locked" else ("403 Forbidden", organiser.sign_in_page("Clé refusée.")))
            elif method == "POST" and path.startswith("/player/"):
                # A player's own page (web/player.html). Like the organiser's requests, a JSON body
                # and a header of its own, which a page from another site cannot send.
                length = int(headers.get("content-length", "0") or 0)
                data = None
                if headers.get("x-pokerace-player") == "1" and headers.get("content-type", "").startswith("application/json") \
                        and 0 < length <= MAX_HTTP_BODY:
                    raw = await asyncio.wait_for(reader.readexactly(length), 10)
                    try:
                        data = json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        pass
                status, answer, extra = (self.player_api(path, data, address, headers) if isinstance(data, dict)
                                         else ("400 Bad Request", {"ok": False, "error": "bad request"}, ""))
                self.save_rooms()  # (a Joker played is kept at once, not a few seconds later)
                body, kind = json.dumps(answer).encode(), "application/json"
            elif path == "/player/me":
                who = self.players.who(headers)
                # (With their game's music settings, for the page's music card: None while it says none.)
                music = next((p.music for p in self._games_of(*who) if p.music is not None), None) if who else None
                if music and "since" in music:  # (the song's time, for the page's player: the relay's clock is not the page's)
                    music = {**{k: v for k, v in music.items() if k != "since"}, "elapsed": int(time.monotonic() - music["since"])}
                here = self._here(address)  # (the names its sign-in offers: player.html's fillNames)
                body, kind, status = json.dumps({"ok": True, **({"room": who[0], "name": who[1], "music": music} if who else {}),
                                                 **({"here": here} if here else {})}).encode(), "application/json", "200 OK"
            elif path == "/whoami":
                # (For the pages' menu: the organiser's page shown only to whoever may open it.)
                body, kind, status = json.dumps({"organiser": self.organiser.may_open(address, headers),
                                                 "player": self.players.who(headers) is not None}).encode(), "application/json", "200 OK"
            elif method == "POST" and path.startswith("/api/"):
                length = int(headers.get("content-length", "0") or 0)
                # (The map's image, in base64, is the one big request.)
                limit = MAX_MAP_IMAGE * 4 // 3 + 4096 if path == "/api/mapimage" else MAX_HTTP_BODY
                if not self.organiser.may_act(address, headers):
                    status, answer = "403 Forbidden", {"ok": False, "error": "organiser key needed"}
                elif not 0 < length <= limit:
                    status, answer = "400 Bad Request", {"ok": False, "error": "bad request"}
                else:
                    raw = await asyncio.wait_for(reader.readexactly(length), 60)
                    try:
                        data = json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        data = None
                    status, answer = self.api(path, data) if isinstance(data, dict) else ("400 Bad Request", {"ok": False, "error": "not JSON"})
                self.save_rooms()  # (a game finished is forgotten at once, not after a restart)
                body, kind = json.dumps(answer).encode(), "application/json"
            elif path == "/state":
                state = {**self.hub.snapshot(), "official": shown_maps()}
                # (A page showing one game, ?jeu=CPU: that game's room as it would be, for when none plays it.)
                view = re.fullmatch(r"jeu=([A-Z0-9]{3})", query)
                if view and view[1] in games.FAMILIES:
                    state["preview"] = self.hub.preview(view[1])
                # (The event tiles are the organiser's alone to see, on their page: not sent to any
                # other browser, a player's signed out included.)
                if not self.organiser.may_open(address, headers):
                    state["rooms"] = [{**r, "events": [], "events_hidden": True, "trail": []} for r in state["rooms"]]  # (and where all were)
                # (Who played outside the race is the organiser's to see; and a Mad episode before it says so.)
                if not self.organiser.may_open(address, headers):
                    # (A secret mission is its own player's to see: the others' are not sent.)
                    me = self.players.who(headers)
                    state["rooms"] = [{**r, "players": [{k: v for k, v in p.items() if k != "watch"} for p in r["players"]],
                                       "event": {k: v for k, v in r["event"].items() if k != "organiser"} if r.get("event") else None,
                                       "plays": {**r["plays"], "missions": {n: m for n, m in r["plays"]["missions"].items()
                                                                            if me == (r["code"], n)}}}
                                      for r in state["rooms"]]
                # (A player's journal is theirs alone, even on the organiser's browser: no one else gets it;
                # the room's log, everyone's, is the organiser's.)
                me, organiser_view = self.players.who(headers), self.organiser.may_open(address, headers)
                state["rooms"] = [{**r, "history": {n: h for n, h in r["history"].items() if me and r["code"] == me[0] and n in self._journal_of(r, me[1])},
                                   "log": r["log"] if organiser_view else []} for r in state["rooms"]]
                body, kind, status = json.dumps(state).encode(), "application/json", "200 OK"
            elif path == "/journal":
                # (The organiser's journal: a room's whole log, every player's lines.)
                code = re.fullmatch(r"room=([A-Za-z0-9]{1,12})", query)
                room = self.hub.rooms.get(code[1].upper()) if code else None
                if not self.organiser.may_open(address, headers):
                    status, answer = "403 Forbidden", {"ok": False, "error": "organiser only"}
                else:
                    status, answer = ("200 OK", {"ok": True, "log": room.log}) if room else ("404 Not Found", {"ok": False, "error": "no such room"})
                body, kind = json.dumps(answer).encode(), "application/json"
            elif re.fullmatch(r"/maps/[A-Z0-9]{3}(\.rom|\.icons)?\.(png|jpg|webp)", path) and (OFFICIAL_DIR / path[6:]).is_file():
                body, kind, status = (OFFICIAL_DIR / path[6:]).read_bytes(), IMAGE_TYPES[path.rsplit(".", 1)[1]][1], "200 OK"
            elif path in ("/", "/index.html"):
                # (No spectators' page: the organiser goes to theirs, unless they play too, everyone
                # else to the players'. A game's view, ?jeu=CPU, goes along.)
                page = "/admin" if self.organiser.may_open(address, headers) and not self.players.who(headers) else "/joueur"
                view = "?" + query if re.fullmatch(r"jeu=[A-Z0-9]{3}", query) else ""
                body, kind, status, extra = b"", "text/plain", "303 See Other", "Location: " + page + view + "\r\n"
            elif path in ("/joueur", "/player.html"):
                body, kind, status = (self.web_dir / "player.html").read_bytes(), "text/html; charset=utf-8", "200 OK"
            elif path in ("/admin", "/admin.html"):
                # (The organiser's only: this PC, or a browser signed in with the key.)
                kind = "text/html; charset=utf-8"
                if self.organiser.may_open(address, headers):
                    body, status = (self.web_dir / "admin.html").read_bytes(), "200 OK"
                elif self.organiser.key:
                    body, status = organiser.sign_in_page(), "200 OK"
                else:
                    body, status = organiser.closed_page(), "403 Forbidden"
            elif path in ("/race.js", "/map.js", "/wheel.js", "/theme.css", "/species_fr.json", *("/" + f.maps for f in games.FAMILIES.values() if f.maps)):
                kind = ("text/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8" if path.endswith(".css")
                        else "application/json")
                body, status = (self.web_dir / path[1:]).read_bytes(), "200 OK"
            elif path == "/sounds/wheel.mp3" and SOUND_FILE.is_file():
                body, kind, status = SOUND_FILE.read_bytes(), "audio/mpeg", "200 OK"
            else:
                body, kind, status = b"not found", "text/plain", "404 Not Found"
            head = (
                f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n{extra}"
                "Cache-Control: no-store\r\nConnection: close\r\n\r\n"
            )
            writer.write(head.encode() + body)
            await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError, ValueError):
            pass
        finally:
            writer.close()

    async def start(self, host: str, game_port: int, web_port: int):
        game = await asyncio.start_server(self.handle_game, host, game_port, limit=MAX_LINE + 2)
        web = await asyncio.start_server(self.handle_http, host, web_port)
        self.clock_task = asyncio.create_task(self.run_clock())
        return game, web


async def main() -> None:
    ap = argparse.ArgumentParser(description="PokeRace relay server")
    ap.add_argument("--host", default="0.0.0.0",
                    help="address to listen on (default: all; 'tailscale': this PC and its Tailscale address only)")
    ap.add_argument("--port", type=int, default=4747, help="port for the games (default 4747)")
    ap.add_argument("--web-port", type=int, default=8080, help="port for the race page (default 8080)")
    ap.add_argument("--max-players", type=int, default=MAX_PLAYERS_PER_ROOM)
    ap.add_argument("--password", default=os.environ.get("POKERACE_PASSWORD"),
                    help="the players' password (default: POKERACE_PASSWORD, which other users of the machine cannot see)")
    ap.add_argument("--admin-key", default=os.environ.get("POKERACE_ADMIN_KEY"),
                    help="the organiser's key for /admin (default: POKERACE_ADMIN_KEY; without one, only this PC can run the race)")
    ap.add_argument("--minutes", type=float, default=race_mod.DEFAULT_MINUTES, help="an episode's length (default 20)")
    ap.add_argument("--roms", default=os.environ.get("POKERACE_ROMS"),
                    help="your ROM, or a folder of them (default: POKERACE_ROMS): event tiles then go only where "
                         "the players can walk to in time (Platinum)")
    args = ap.parse_args()
    roms = terrain.Library(args.roms, log=lambda text: print(text, flush=True))
    if args.roms:
        print("[pokerace] ROMs: %s" % (", ".join(sorted(roms.roms)) or "none found in " + args.roms), flush=True)
        drawn = draw_town_maps(roms)
        if drawn:
            print("[pokerace] the game's own Town Map behind the race pages, placed by itself: %s" % ", ".join(drawn), flush=True)
        drawn = icons.draw(roms, OFFICIAL_DIR)
        if drawn:
            print("[pokerace] the Pokemon's icons in the race pages' teams: %s" % ", ".join(drawn), flush=True)
    server = RelayServer(Hub(args.max_players, args.minutes, roms=roms, grids=OFFICIAL_DIR), password=args.password, admin_key=args.admin_key,
                         odds_file=ODDS_FILE, rules_file=RULES_FILE, rooms_file=ROOMS_FILE)
    tailnet = friends.tailscale_addresses()
    host = args.host
    if host == "tailscale":
        # (Friends on the tailnet and this PC, and no one else on the network it is on.)
        if not tailnet:
            raise SystemExit("[pokerace] this PC has no Tailscale address: start Tailscale first")
        host = ["127.0.0.1", *tailnet]
    try:
        game, web = await server.start(host, args.port, args.web_port)
    except OSError as e:
        # (The usual one: a relay already running, started in another window.)
        raise SystemExit(f"[pokerace] cannot listen on port {args.port} or {args.web_port}: {e.strerror}\n"
                         "[pokerace] is a PokeRace relay already running? Stop it (Ctrl+C in its window) or use --port / --web-port")
    print(f"[pokerace] games on port {args.port}, players' page on http://localhost:{args.web_port}/joueur, "
          f"organiser's page on http://localhost:{args.web_port}/admin", flush=True)
    if tailnet and args.host in ("0.0.0.0", "tailscale"):
        print(f"[pokerace] over Tailscale: friends put server={tailnet[0]}:{args.port} in their pokerace.cfg "
              f"(python pokerace/friends.py makes their download); race page http://{tailnet[0]}:{args.web_port}/", flush=True)
    if not args.password and args.host not in ("127.0.0.1", "localhost", "::1"):
        print("[pokerace] no password: anyone who can reach this port can join (set POKERACE_PASSWORD)", flush=True)
    async with game, web:
        await asyncio.gather(game.serve_forever(), web.serve_forever())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
