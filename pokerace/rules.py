"""A PokeRace's rules, set by the organiser before the race (the mutator), and what the relay does
about them.

Modes:
- classic: no rule.
- nuzlocke: a Pokemon that faints is dead, and one healed afterwards is knocked out again; only the
  first Pokemon caught at each place counts (a second is reported; the starter is apart).
- nuzlocke_soullink: a Nuzlocke where, in 2v2, the teammates' Pokemon caught at the same place are
  linked: a death takes the linked Pokemon with it, for good. (There is no Soul-Link without the
  Nuzlocke: a room's rules kept from before with the "soullink" mode alone play this one.)

Formats: 1v1 (each for themselves) or 2v2 (two teams of two, as the organiser splits them);
Soul-Link needs 2v2. Catch-up: at each episode's start, this many bonus-only event tiles for each
player of the side furthest behind (badges, then the levels of their teams).

The tracker works from the parties the games send ([species, level, hp, max hp, status, egg,
personality, met location]); the Pokemon it says to knock out go to their games as effects,
applied on the overworld (frontend/mp_effects.h).

Trades (the Wi-Fi Club's own) are for teammates: a Pokemon keeps its death and its Soul-Link (its
catcher's) wherever it goes, and the room's log says who gave whom, one given to a rival (anyone
in 1v1) as against the rules, for the organiser. In Soul-Link a Pokemon is traded only for the one
linked to it: one received otherwise (no link yet, its linked one kept, from a rival) is knocked
out for good, as a forbidden catch is.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import episodes
import games

MODES = ("classic", "nuzlocke", "nuzlocke_soullink")
NUZLOCKE = ("nuzlocke", "nuzlocke_soullink")
SOULLINK = ("nuzlocke_soullink",)
OLD_MODES = {"soullink": "nuzlocke_soullink"}  # (a mode of before, as it is played now)
FORMATS = ("1v1", "2v2")
MAX_CATCH_UP = 10
MAX_EPISODE_TILES = 10  # (episode_tiles: the event tiles each player gets within reach at each episode's start)
VISION = ("scout", "blind")  # the wheel's effects on who sees whom (sees), for an episode
# Who sees whom on the overworld: teammates only (rivals with the scout bonus), or everyone.
VISIBILITIES = ("teams", "all")
# (The switches: the wheel turning by itself at an episode's end, and the event tiles, catch-up's too.)
# (duel_pause: the race waits during a duel, and only the duellists play: duels.py.)
# (locks: in a race, no fast forward or save states, a game that loses the relay waits for it, and
# play outside the race is shown to the organiser: multiplayer.h, playtime.py.)
# (same_time: every game's DS clock is the organiser's, so day and night, and with them the wild
# Pokemon and some evolutions, are the same for all: main.cpp.)
# (recap: at an episode's end, each player's badges, best level and deaths in the room's log.)
# (speed: every game runs this many times faster; a duel at the Wi-Fi Club runs at its own speed:
# multiplayer.h, RaceSpeed. The effects' times are in seconds of play as a player feels them, at any
# speed: mp_effects.h, StartConsole.)
SPEEDS = (1, 2, 3)
# (lean: the wheel's lean on the story, the points of bonus share a point of gap with the room's
# mean is worth, ahead fewer bonuses, behind more: effects.tilt; 0, none.)
LEANS = (0, 0.5, 1.25, 2, 3)
DEFAULT = {"mode": "classic", "format": "1v1", "teams": {"A": [], "B": []}, "catch_up": 3, "episode_tiles": 0,
           "visibility": "teams", "wheel": True, "events": True, "duel_pause": True, "locks": True,
           "same_time": True, "recap": True, "speed": 2, "lean": 1.25,
           "stock": True, "missions": True, "revenge": True, "bets": True,
           "legend_streak": 4, "legend_choices": 3, "leash": 96, "new_save": True}
# (new_save: a blank save starts its player's run again on its own, camps.py; off, the organiser does.)
# (leash: in a Soul-Link, how far apart the teammates may be, in tiles (0: no leash); server.Hub._leash.
# 96, three maps of the game: the next route or town over, not the next Gym alone.)
LEASHES = (32, 640)
# (legend_streak: the missions done in a row that give the choice of a legend, 0 for none;
# legend_choices: how many legends the streak gives to choose from.)
LEGEND_STREAKS = (0, 10)
LEGEND_CHOICES = (2, 6)
# (stock: some bonuses kept in the player's inventory, used from their page; missions: a secret
# mission each episode; revenge: the last one chooses the first one's malus at each episode's end;
# bets: bets on the next badge and bounties on a rival, from the player pages: strategy.py.)
STRATEGY_SWITCHES = ("stock", "missions", "revenge", "bets")
NAME_RE = re.compile(r"^[A-Z0-9 _\-]{1,12}$")  # as the relay wants them
SPECIES_FILE = Path(__file__).with_name("web") / "species_fr.json"
WEB_DIR = Path(__file__).with_name("web")
_map_names: dict = {}  # a pair's maps' table (games.Family.maps) -> its maps' names
_zone_french: dict = {}  # the zones' French names the pairs' tables bring ("french"), as they are read
_map_parents: dict = {}  # a pair's maps' table -> each map's zone it is inside ("parent": None outside), or None
# A word that starts a map's floor, room or half, from the third word on: what goes for its zone.
ZONE_CUT = re.compile(r"^(B?\d+F|\d+|Route|North|South|East|West|Northeast|Northwest|Southeast|Southwest|Outside|Inside|Rooms?"
                      r"|Left|Right|Low|Drained|Entrance|Pillar|Giratina|Maniac|Dining|Side|Corridor|Back|Tunnel|Building|Shrine)$")
# Platinum's zones' names in French where they differ (as web/map.js's FRENCH has them; the other
# pairs' tables bring theirs).
ZONE_FRENCH = {
    "Mt Coronet": "Mont Couronné", "Iron Island": "Île de Fer", "Victory Road": "Route Victoire",
    "Eterna Forest": "Forêt Vestigion", "Great Marsh": "Grand Marais", "Lake Verity": "Lac Vérité",
    "Lake Valor": "Lac Courage", "Lake Acuity": "Lac Savoir", "Verity Lakefront": "Lac Vérité",
    "Valor Lakefront": "Lac Courage", "Acuity Lakefront": "Lac Savoir", "Old Chateau": "Vieux Château",
    "Oreburgh Mine": "Mine de Charbourg", "Snowpoint Temple": "Temple de Frimapic", "Solaceon Ruins": "Ruines Bonville",
    "Stark Mountain": "Mont Abrupt", "Turnback Cave": "Grotte Retour", "Wayward Cave": "Grotte Égarée",
    "Fuego Ironworks": "Forge Fuego", "Valley Windworks": "Les Éoliennes", "Fullmoon Island": "Île Pleine Lune",
    "Newmoon Island": "Île Nouvellune", "Flower Paradise": "Paradis Fleuri", "Spring Path": "Chemin Source",
    "Seabreak Path": "Passage Marin", "Pal Park": "Parc des Amis",
}
_species: list = []


def species_name(species: int) -> str:
    """A species' French name, for the room's log."""
    global _species
    if not _species:
        try:
            _species = json.loads(SPECIES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _species = [""]
    return _species[species] if 0 < species < len(_species) else "n° %d" % species


def zone(header: int, maps: str | None) -> str:
    """A map's Nuzlocke zone, after its pair's maps' table (`maps`: games.Family.maps): its name
    without the floor, the room or the half (Mt Coronet's floors are one zone; Route 204 South and
    North another; Great Marsh 1 to 6 a third). A pair with no table yet: each map is a zone."""
    if maps not in _map_names:
        try:
            table = json.loads((WEB_DIR / maps).read_text(encoding="utf-8")) if maps else {}
        except (OSError, ValueError):
            table = {}
        _map_names[maps] = table.get("names", [])
        _map_parents[maps] = table.get("parent")
        _zone_french.update(table.get("french", {}))
    names = _map_names[maps]
    words = (names[header] if 0 <= header < len(names) else "").split()
    for i in range(2, len(words)):
        if ZONE_CUT.match(words[i]):
            words = words[:i]
            break
    return " ".join(words) or "carte %d" % header


def zones(maps: str | None) -> set:
    """Every zone of a pair's maps' table."""
    zone(0, maps)  # (its table read)
    return {zone(h, maps) for h in range(len(_map_names[maps]))}


def maps_of(zone_: str, maps: str | None) -> list:
    """A zone's maps (their headers), by its pair's table: where a Soul-Link's owed shiny may come."""
    zone(0, maps)  # (its table read)
    return [h for h in range(len(_map_names[maps])) if zone(h, maps) == zone_]


def inside(header: int, maps: str | None) -> bool:
    """Whether a map is inside another (a building, a cave's floor), by its pair's table; True with
    no table. Black 2's Castelia City or a bridge is on a grid of its own, and no building."""
    zone(0, maps)  # (its table read)
    parents = _map_parents.get(maps)
    return parents is None or not 0 <= header < len(parents) or parents[header] is not None


def town_zone(header: int, maps: str | None) -> str:
    """Where a Pokemon given on a map counts (Nuzlocke): a town's building is its town ("Goldenrod
    City Bills House": Goldenrod City, whose wild ones it then shares), any other map its zone."""
    words = zone(header, maps).split()
    town = next((i for i, w in enumerate(words) if w in ("City", "Town")), len(words) - 1)
    return " ".join(words[:town + 1])


def zone_name(zone_: str) -> str:
    """A zone's name for the room's log, in French (its pair's table read by zone)."""
    return _zone_french.get(zone_) or ZONE_FRENCH.get(zone_, zone_)


def check(body: dict) -> dict:
    """The organiser's rules, checked (ValueError says what is wrong)."""
    mode, form, catch_up, teams = body.get("mode"), body.get("format"), body.get("catch_up"), body.get("teams")
    mode = OLD_MODES.get(mode, mode) if isinstance(mode, str) else mode
    if mode not in MODES:
        raise ValueError("no such mode")
    if form not in FORMATS:
        raise ValueError("the format is 1v1 or 2v2")
    if mode in SOULLINK and form != "2v2":
        raise ValueError("Soul-Link links teammates: it needs 2v2")
    if isinstance(catch_up, bool) or not isinstance(catch_up, int) or not 0 <= catch_up <= MAX_CATCH_UP:
        raise ValueError("0 to %d catch-up tiles" % MAX_CATCH_UP)
    # (Came later too: an organiser's page of before leaves it as it comes.)
    episode_tiles = body.get("episode_tiles", DEFAULT["episode_tiles"])
    if isinstance(episode_tiles, bool) or not isinstance(episode_tiles, int) or not 0 <= episode_tiles <= MAX_EPISODE_TILES:
        raise ValueError("0 to %d tiles each episode" % MAX_EPISODE_TILES)
    teams = teams if form == "2v2" else {"A": [], "B": []}
    if not (isinstance(teams, dict) and set(teams) == {"A", "B"} and all(
            isinstance(t, list) and len(t) <= 2 and all(isinstance(n, str) and NAME_RE.match(n.strip().upper()) for n in t)
            for t in teams.values())):
        raise ValueError("two teams of two players at most")
    a, b = ([n.strip().upper() for n in teams[k]] for k in ("A", "B"))
    if set(a) & set(b) or len(set(a)) != len(a) or len(set(b)) != len(b):
        raise ValueError("a player in one team only")
    # (The switches came later: an organiser's page of before leaves them as they come.)
    visibility, wheel, events, duel_pause, locks, same_time, recap, speed, lean, new_save = (body.get(k, DEFAULT[k]) for k in (
        "visibility", "wheel", "events", "duel_pause", "locks", "same_time", "recap", "speed", "lean", "new_save"))
    if visibility not in VISIBILITIES:
        raise ValueError("visibility: teams or all")
    switches = {k: body.get(k, DEFAULT[k]) for k in STRATEGY_SWITCHES}
    legend_streak, legend_choices = body.get("legend_streak", DEFAULT["legend_streak"]), body.get("legend_choices", DEFAULT["legend_choices"])
    if isinstance(legend_streak, bool) or not isinstance(legend_streak, int) or not (
            legend_streak == 0 or 2 <= legend_streak <= LEGEND_STREAKS[1]):
        raise ValueError("the legend's streak is 0 (none) or 2 to %d missions" % LEGEND_STREAKS[1])
    if isinstance(legend_choices, bool) or not isinstance(legend_choices, int) or not LEGEND_CHOICES[0] <= legend_choices <= LEGEND_CHOICES[1]:
        raise ValueError("%d to %d legends to choose from" % LEGEND_CHOICES)
    leash = body.get("leash", DEFAULT["leash"])
    if isinstance(leash, bool) or not isinstance(leash, int) or not (leash == 0 or LEASHES[0] <= leash <= LEASHES[1]):
        raise ValueError("the Soul-Link's leash is 0 (none) or %d to %d tiles" % LEASHES)
    if not all(isinstance(v, bool) for v in switches.values()):
        raise ValueError("the inventory, the missions, the revenge and the bets are on (true) or off (false)")
    if not all(isinstance(v, bool) for v in (wheel, events, duel_pause, locks, same_time, recap, new_save)):
        raise ValueError("the wheel, the event tiles, the duels' battle mode, the locks, the same time, the recap and the new save are on (true) or off (false)")
    if speed not in SPEEDS or isinstance(speed, bool):
        raise ValueError("the game's speed is 1, 2 or 3")
    if lean not in LEANS or isinstance(lean, bool):
        raise ValueError("the wheel's lean is one of %s" % ", ".join(map(str, LEANS)))
    random_events = episodes.check_rules(body)  # (the random events' chance and weights)
    return {**random_events, "mode": mode, "format": form, "teams": {"A": a, "B": b}, "catch_up": catch_up, "episode_tiles": episode_tiles,
            "visibility": visibility, "wheel": wheel, "events": events, "duel_pause": duel_pause, "locks": locks,
            "same_time": same_time, "recap": recap, "speed": speed, "lean": lean, **switches,
            "legend_streak": legend_streak, "legend_choices": legend_choices, "leash": leash, "new_save": new_save}


def teammate(rules: dict, name: str) -> str | None:
    """A player's teammate in 2v2 (the other one of their team), if any."""
    for team in rules["teams"].values():
        if name in team and len(team) == 2:
            return team[1 - team.index(name)]
    return None


def sees(rules: dict, vision: dict, now: float, viewer: str, target: str) -> bool:
    """Whether a player's game shows another player: everyone with the "all" visibility; otherwise
    a teammate always, unless either of them has the "blind" forfeit, and a rival (anyone in 1v1)
    only to a player with the "scout" bonus. `vision`: player name -> {kind: until}, both on the
    race's played time (`now`, Race.elapsed)."""
    if rules["visibility"] == "all":
        return True
    on = lambda name, kind: vision.get(name, {}).get(kind, 0) > now
    if teammate(rules, viewer) == target:
        return not (on(viewer, "blind") or on(target, "blind"))
    return on(viewer, "scout")


def sides(rules: dict, names: list) -> list:
    """The sides of the race among these players: the teams in 2v2 (a player in none is a side of
    their own), each player in 1v1."""
    if rules["format"] != "2v2":
        return [[n] for n in names]
    teams = [[n for n in t if n in names] for t in rules["teams"].values()]
    return [t for t in teams if t] + [[n] for n in names if not any(n in t for t in teams)]


def trailing(rules: dict, progress: dict) -> list:
    """The players of the side furthest behind, from each player's (badges, levels of the team):
    by their badges on average, then the levels. Nobody when there is a single side."""
    found = sides(rules, list(progress))
    if len(found) < 2:
        return []
    score = lambda side: (sum(progress[n][0] for n in side) / len(side), sum(progress[n][1] for n in side))
    return min(found, key=score)


@dataclass
class Mon:
    species: int
    met: int
    order: int                 # the how-manyth of the player's Pokemon seen (0: the first, their starter)
    dead: bool = False
    hp: int | None = None      # as last seen
    void: str = ""             # out for good, and not a death: "catch" or "gift" (against the first-encounter rule), "before", "second" (the wheel's Deuxième chance), "trade" or "lost" (Soul-Link: its pair missed)
    hardcore: bool = False     # dead in a Hardcore episode, out of a Nuzlocke (episodes.py): dead for good all the same
    gift: bool | str = False   # given by the relay, no catch: True a streak of missions' legend (strategy.py), linked to the teammate's; "eggN" a wheel's egg (eggs.py), linked to the teammate's of the same pair
    waiting: bool = False      # a Soul-Link's gift with no teammate's to link to yet, or one brought back by a Deuxième chance till its new pair (Tracker.unorphan): kept knocked out, not dead
    before: bool = False       # in its game's first party of the race: there before it, no catch of it (Tracker.update)
    orphan: bool = False       # dead only for its Soul-Link pair's missed first encounter (Tracker.redo_end): a Deuxième chance there brings it back (unorphan)


@dataclass
class Tracker:
    """Each player's Pokemon as their parties showed them (by personality), for the rules."""
    mons: dict = field(default_factory=dict)  # player name -> {personality: Mon}
    zones: dict = field(default_factory=dict)      # player name -> {zone: the personality of its first encounter}
    forbidden: dict = field(default_factory=dict)  # player name -> personalities met where a catch was not theirs
    holders: dict = field(default_factory=dict)    # (catcher, personality) -> the player whose game had it last (trades)
    revives: dict = field(default_factory=dict)    # player name -> the wheel's revives their game used, no dead one back yet
    given: dict = field(default_factory=dict)      # player name -> the wheel's revives given them, not yet said used
    shinies: dict = field(default_factory=dict)    # player name -> the zones where their one shiny catch was allowed
    gifts: dict = field(default_factory=dict)      # player name -> what the relay gave them, not seen yet: a legend's species, or [species, "eggN"] an egg's
    wild: dict = field(default_factory=dict)       # player name -> the personalities their wild battles met (Nuzlocke)
    eggs: dict = field(default_factory=dict)       # player name -> the personalities seen as eggs in their party
    redo: dict = field(default_factory=dict)       # player name -> {zone: its first encounter's personality, its battle to judge (0: a Deuxième chance's, to come)}: Soul-Link
    missed: dict = field(default_factory=dict)     # player name -> the zones whose first encounter they missed (Soul-Link: no pair there, redo_end)
    died: list = field(default_factory=list)       # (catcher, personality) of those the last update saw die: their game names them
    owed: dict = field(default_factory=dict)       # player name -> zone -> {"by", "species"}: the teammate's shiny that owes them one there (Soul-Link)
    wheel: dict = field(default_factory=dict)      # player name -> the wheel's Soul-Link shinies still to meet, each pair's key (Hub._effects)
    keyed: dict = field(default_factory=dict)      # player name -> personality -> {"key", "species"}: a wheel's shiny met, linked to the teammate's of its key

    def forget(self, name: str) -> None:
        """A player's run started again (camps.py): their Pokemon, zones and all the rest gone."""
        for known in (self.mons, self.zones, self.forbidden, self.revives, self.given, self.shinies,
                      self.gifts, self.wild, self.eggs, self.redo, self.missed, self.owed, self.wheel, self.keyed):
            known.pop(name, None)
        self.holders = {k: v for k, v in self.holders.items() if name not in (k[0], v)}
        self.died = [d for d in self.died if d[0] != name]

    def dead(self, name: str) -> list:
        """The dead Pokemon in a player's game: one traded in counts, one traded away no longer."""
        return [pid for owner, mons in self.mons.items() for pid, m in mons.items()
                if m.dead and not m.void and self.holders.get((owner, pid), owner) == name]

    def pairs(self, rules: dict, team: list) -> list:
        """A 2v2 team's Soul-Link pairs, for the pages: each of the first player's Pokemon with the
        teammate's linked one (None until caught), then the teammate's not linked yet; each as
        {"player", "pid", "species", "name", "dead"}, with the zone where it was met when known."""
        if len(team) != 2:
            return []
        first, second = team
        known = lambda name, pid: {"player": name, "pid": pid, "species": self.mons[name][pid].species,
                                   "name": species_name(self.mons[name][pid].species), "dead": self.mons[name][pid].dead}
        where = lambda name, pid: next((zone_name(z) for z, p in self.zones.get(name, {}).items() if p == pid), "")
        out, linked = [], set()
        for pid, mon in sorted(self.mons.get(first, {}).items(), key=lambda kv: kv[1].order):
            if mon.void:
                continue
            other = self.link(rules, first, pid)
            if other:
                linked.add(other[1])
            out.append({"a": known(first, pid), "b": known(*other) if other else None,
                        "zone": where(first, pid) or (where(*other) if other else "")})
        for pid, mon in sorted(self.mons.get(second, {}).items(), key=lambda kv: kv[1].order):
            if not mon.void and pid not in linked:
                out.append({"a": None, "b": known(second, pid), "zone": where(second, pid)})
        return out

    def unpaired(self, rules: dict, team: list, parties: dict) -> list:
        """A 2v2 Soul-Link team's Pokemon in a party whose linked one, caught and alive, is not in the
        teammate's party (in a box): each as {"player", "pid", "species", "mate", "mate_pid",
        "mate_species"}. `parties`: each player's party as their game last sent it."""
        if len(team) != 2 or any(n not in parties for n in team):
            return []
        here = {n: [e[6] for e in parties[n] or [] if len(e) >= 8 and not e[5]] for n in team}  # (no eggs)
        out = []
        for name, mate in (team, team[::-1]):
            for pid in here[name]:
                # (One traded in is its catcher's, linked as theirs: Tracker.fallen.)
                owner = next((o for (o, p), h in self.holders.items() if p == pid and h == name), name)
                mon = self.mons.get(owner, {}).get(pid)
                linked = self.link(rules, owner, pid) if mon and not (mon.dead or mon.waiting) else None
                other = self.mons[linked[0]][linked[1]] if linked else None
                if other is None or other.dead or other.void or linked[1] in here[mate]:
                    continue
                out.append({"player": name, "pid": pid, "species": mon.species,
                            "mate": mate, "mate_pid": linked[1], "mate_species": other.species})
        return out

    def catchable(self, name: str, zone_: str, mate: str | None = None) -> bool:
        """Whether a player's first catch in a zone is still to make (the Nuzlocke's rule; in a
        Soul-Link, `mate` the teammate, not if they missed theirs there)."""
        return zone_ not in self.zones.get(name, {}) and zone_ not in self.missed.get(mate, ())

    def encounter(self, name: str, zone_: str, pid: int, species: int, shiny: bool, roamer: bool, balls: bool,
                  fixed: frozenset = games.LEGENDARIES, mate: str | None = None, rolled: bool = False) -> str:
        """A wild Pokemon a player's game met (Nuzlocke), for the first-encounter rule: "first" (its
        zone's first, the one to catch there), "shiny" (the shiny clause: one shiny a zone, even with
        its first encounter past; a zone's first that is a shiny is that one), "fixed" (always
        catchable: the static clause, a roamer is fixed too), "again" (its zone's first encounter is
        past, or its shiny: no catch), "lost" (its zone's first, no catch: the teammate missed theirs
        there, no pair for it), or "" (no Poké Ball yet: it does not count, as the starter's first
        battle). `fixed`: the game's own static clause (games.fixed), by species, unless the game
        says the field `rolled` it (the grass, water, a rod: a randomised ROM's legend there is a
        zone's encounter like any, asked on 21 November 2026); `mate`: the Soul-Link teammate,
        whose first encounters and the player's are judged as their battles end (redo_end). (Only in
        a Nuzlocke: server.Hub.encounter.)"""
        self.wild.setdefault(name, set()).add(pid)  # (any wild one: not a gift, update)
        if roamer or (species in fixed and not rolled):
            return "fixed"
        if not balls:
            return ""
        zones, shinies = self.zones.setdefault(name, {}), self.shinies.setdefault(name, {})
        if zones.setdefault(zone_, pid) == pid:
            if mate is not None and not shiny and zone_ in self.missed.get(mate, ()):
                self.forbidden.setdefault(name, set()).add(pid)
                return "lost"
            if mate is not None or self.redo.get(name, {}).get(zone_) == 0:
                self.redo.setdefault(name, {})[zone_] = pid  # (caught or not, its battle over: redo_end)
            if shiny:
                shinies.setdefault(zone_, pid)
            return "first"
        if shiny and shinies.setdefault(zone_, pid) == pid:
            return "shiny"
        self.forbidden.setdefault(name, set()).add(pid)
        return "again"

    def done_here(self, name: str, zone_: str) -> dict:
        """What a player did in a zone, for the wheel's Deuxième chance: "normal" (its first
        encounter) and "shiny" (its shiny, when not that one), each the personality met, caught or
        not (Tracker.mons has it when caught)."""
        normal, shiny = self.zones.get(name, {}).get(zone_), self.shinies.get(name, {}).get(zone_)
        return {"normal": normal, "shiny": shiny if shiny != normal else None}

    def second_chance(self, name: str, zone_: str, shiny: bool) -> Mon | None:
        """The wheel's Deuxième chance (strategy.py): a player's catch in a zone undone, its first
        encounter (with `shiny`, its shiny) to make again. The Pokemon caught there is out for good
        ("second": no link falls with it, its teammate's linked one goes with the next catch there,
        as Tracker.link goes by the zone); none when the catch was missed or it is dead already.
        KeyError: nothing of that kind done there."""
        zones, shinies = self.zones.get(name, {}), self.shinies.get(name, {})
        pid = (shinies if shiny else zones)[zone_]
        if zones.get(zone_) == pid:
            self.redo.setdefault(name, {})[zone_] = 0  # (its new first encounter: the teammate's linked one waits for it)
            self.missed.get(name, set()).discard(zone_)
        for slots in (zones, shinies):
            if slots.get(zone_) == pid:
                del slots[zone_]  # (a zone's first encounter that is a shiny is both)
        mon = self.mons.get(name, {}).get(pid)
        if mon is None or mon.dead or mon.void:
            return None
        mon.dead, mon.void = True, "second"
        return mon

    def redo_end(self, rules: dict, name: str, full: bool) -> list:
        """A Soul-Link's zone first encounters (a Deuxième chance's new ones too) whose battles are
        over, against the teammate's there. Caught (its game showed it), or not seen with a full
        party (a catch then goes to a box): it and the teammate's stay usable, pair or not (asked on
        21 November 2026). Missed: the teammate's linked one dies, no other catch there to link to,
        and theirs to come there is none (encounter: "lost"). Those dying, as (their player,
        personality, zone)."""
        out, partner = [], teammate(rules, name)
        for zone_, pid in list(self.redo.get(name, {}).items()):
            if not pid:
                continue
            del self.redo[name][zone_]
            if rules["mode"] not in SOULLINK or partner is None:
                continue
            theirs = self.zones.get(partner, {}).get(zone_)
            other, mine = self.mons.get(partner, {}).get(theirs), self.mons.get(name, {}).get(pid)
            if mine is not None or full:
                continue
            self.missed.setdefault(name, set()).add(zone_)
            if theirs is not None and other is None:
                self.forbidden.setdefault(partner, set()).add(theirs)  # (in a box maybe: out as it comes out, update)
            if other is None or other.dead or other.void:
                continue
            # (Dead for good: seen with HP again, it is knocked out again. Unless the player's
            # Deuxième chance there gives it a pair again: unorphan.)
            other.dead, other.hp, other.waiting, other.orphan = True, 0, False, True
            out.append((partner, theirs, zone_))
        return out

    def orphan(self, mate: str | None, zone_: str) -> int | None:
        """The teammate's first encounter in a zone, dead only for the player's missed one there
        (redo_end), as its personality; None when there is none."""
        pid = self.zones.get(mate, {}).get(zone_)
        mon = self.mons.get(mate, {}).get(pid)
        return pid if mon is not None and mon.orphan and mon.dead else None

    def unorphan(self, mate: str | None, zone_: str) -> int | None:
        """The player's Deuxième chance in a zone where they missed their first encounter: the
        teammate's one there, dead for it (orphan), is back, knocked out, waiting for the new catch
        (Mon.waiting): usable once it is seen, dead again if it is missed (redo_end)."""
        pid = self.orphan(mate, zone_)
        if pid is not None:
            mon = self.mons[mate][pid]
            mon.dead, mon.orphan, mon.waiting = False, False, True
        return pid

    def refused(self, mate: str | None, zone_: str) -> int | None:
        """The teammate's first encounter in a zone refused for the player's missed one there
        (encounter: "lost"; or met but unseen then, redo_end), as its personality; None when there
        is none."""
        pid = self.zones.get(mate, {}).get(zone_)
        return pid if pid is not None and pid in self.forbidden.get(mate, ()) else None

    def reopen(self, mate: str | None, zone_: str) -> int | None:
        """The player's Deuxième chance in a zone where they missed their first encounter: the
        teammate's first there, refused for it, is undone, theirs to make again, to go with the
        player's new one. (Still forbidden itself: caught all the same, it is out as it comes out.)"""
        pid = self.refused(mate, zone_)
        if pid is not None:
            del self.zones[mate][zone_]
            self.redo.get(mate, {}).pop(zone_, None)
        return pid

    def link(self, rules: dict, name: str, pid: int) -> tuple | None:
        """The teammate's Pokemon linked to this one (as (their name, its personality)), if there is
        one yet: a zone's first encounter, as the games told the relay, with the teammate's first in
        that zone; a zone's shiny with the teammate's shiny there (their owed one, Hub._owe_shiny),
        even a zone's first that is one; the wheel's two shinies of a spin together (Tracker.keyed);
        any other caught at the same place, the same how-manyth there."""
        partner = teammate(rules, name)
        mine = self.mons.get(name, {})
        if partner is None or pid not in mine or mine[pid].void:
            return None
        firsts = {n: {p: z for z, p in self.zones.get(n, {}).items()} for n in (name, partner)}
        shinies = {n: {p: z for z, p in self.shinies.get(n, {}).items()} for n in (name, partner)}
        theirs_all = self.mons.get(partner, {})
        valid = lambda other: (partner, other) if other in theirs_all and not theirs_all[other].void else None
        keyed = {n: self.keyed.get(n, {}) for n in (name, partner)}
        if pid in keyed[name]:  # (the wheel's shiny, with the teammate's of the same spin, wherever met)
            return valid(next((p for p, k in keyed[partner].items() if k["key"] == keyed[name][pid]["key"]), None))
        if pid in shinies[name] and not mine[pid].gift:
            other = self.shinies.get(partner, {}).get(shinies[name][pid])
            return None if other in keyed[partner] else valid(other)
        if pid in firsts[name] and not mine[pid].gift:
            # (Not by the place it was met at: a used save's Pokemon of before the race, out of a box
            # and met on the same route long ago, would take its place. The teammate's first there a
            # shiny: linked to this player's shiny there instead.)
            other = self.zones.get(partner, {}).get(firsts[name][pid])
            return None if other in shinies[partner] else valid(other)
        # (A streak's legend goes with the teammate's, in the order they came, an egg's Pokemon with
        # the one of the teammate's egg laid with it: where it was "met" is where its game made it,
        # no place of the race's.)
        if mine[pid].gift:
            same = lambda n, p, m, key=mine[pid].gift: m.gift == key
        else:
            same = lambda n, p, m, met=mine[pid].met: m.met == met and not m.gift and p not in firsts[n] and p not in shinies[n]
        rank = sorted((m.order, p) for p, m in mine.items() if same(name, p, m) and not m.void).index((mine[pid].order, pid))
        theirs = sorted((m.order, p) for p, m in theirs_all.items() if same(partner, p, m) and not m.void)
        return (partner, theirs[rank][1]) if rank < len(theirs) else None

    def fallen(self, rules: dict, holder: str, pid: int) -> tuple:
        """A Pokemon knocked out by its link, as update gives it (the game holding it, its
        personality): its species and the linked one's, which fell first (0 when not known)."""
        owner = next((o for (o, p), h in self.holders.items() if p == pid and h == holder), holder)
        mine, other = self.mons.get(owner, {}).get(pid), self.link(rules, owner, pid)
        return mine.species if mine else 0, self.mons[other[0]][other[1]].species if other else 0

    def update(self, rules: dict, name: str, party: list, where: str = "") -> tuple[list, list]:
        """A player's party as their game sent it: what to note in the room's log, and the Pokemon to
        knock out, as (player name, personality, why: "dead", "link", "catch", "gift", "before" or
        "trade"). `where`: the player's zone now (town_zone), where one given them counts."""
        notes, knock = [], []
        self.died = []
        nuzlocke = rules["mode"] in NUZLOCKE
        hardcore = bool(rules.get("hardcore"))  # (a Hardcore episode: its knock-outs deaths, Nuzlocke or not)
        soullink = rules["mode"] in SOULLINK and rules["format"] == "2v2"
        first = name not in self.mons
        known = self.mons.setdefault(name, {})
        here = {entry[6] for entry in party if len(entry) >= 8}
        # (A game's first party of the race was there before it: no catch of the race's, out of a
        # Nuzlocke. Not a new game's lone Pokemon or a starter's line, which the race expects, nor
        # one another game here has already: the same save under a new name.)
        lone = len([e for e in party if len(e) >= 8 and not e[5]]) == 1
        elsewhere = {p for n, mons in self.mons.items() if n != name for p in mons}
        for entry in party:
            if len(entry) >= 8 and entry[5]:
                self.eggs.setdefault(name, set()).add(entry[6])  # (hatched, no gift: update)
            if len(entry) < 8 or entry[5]:
                continue  # (an egg, or a game that does not say who it is)
            species, hp, pid, met = entry[0], entry[2], entry[6], entry[7]
            # (A Pokemon traded in stays its catcher's: not a catch of this player's, its Soul-Link
            # theirs, and its death and HP as last seen, so one traded knocked out does not die again.
            # A game's first party is all its own: two games from one save share their personalities.)
            owner = name if first or pid in known else next((n for n, mons in self.mons.items() if pid in mons), name)
            mon = self.mons[owner].get(pid)
            if mon is None:
                mon = known[pid] = Mon(species, met, len(known))
                mon.before = first and not lone and not games.starter(species) and pid not in elsewhere
                gifts = self.gifts.get(name, [])
                gift = next((g for g in gifts if (g[0] if isinstance(g, list) else g) == species), None)
                if gift is not None:
                    # (The legend of a streak of missions, or an egg's Pokemon: no catch, no zone, its own link.)
                    gifts.remove(gift)
                    mon.gift = gift[1] if isinstance(gift, list) else True
                    notes.append(("🌟 %s de %s : le légendaire de sa série de missions" if mon.gift is True else
                                  "🐣 %s de %s : sorti de son œuf") % (species_name(species), name))
                elif nuzlocke and pid in self.forbidden.get(name, ()):
                    # (Caught where the game should have refused the Balls: the Great Marsh's Safari
                    # Balls, a game away from the relay at the time; a zone's first whose Soul-Link
                    # pair was missed. Out of the game for good.)
                    lost = pid in self.zones.get(name, {}).values()
                    mon.dead, mon.void = True, "lost" if lost else "catch"
                    knock.append((name, pid, mon.void))
                    notes.append(("💔 %s de %s : sa paire est ratée (Soul-Link), K.O. imposé" if lost else
                                  "🚫 %s de %s : capture interdite au Nuzlocke (zone déjà faite), K.O. imposé") % (species_name(species), name))
                elif nuzlocke and where and not first and mon.order > 0 and pid not in self.wild.get(name, ()) \
                        and pid not in self.eggs.get(name, ()):
                    # (Given by someone of the game's, no wild battle of it: the catch of the zone the
                    # player is in, its first encounter or its shiny, else out for good.)
                    # shortcut: one given with a full party comes out of a box later, counted where it does.
                    how = self.encounter(name, where, pid, species, len(entry) > 8 and bool(entry[8]), False, True, frozenset())
                    mon_, place = species_name(species), zone_name(where)
                    if how == "again":
                        mon.dead, mon.void = True, "gift"
                        knock.append((name, pid, "gift"))
                        notes.append("🚫 %s de %s : reçu à %s, zone déjà faite, K.O. imposé" % (mon_, name, place))
                    else:
                        notes.append(("🎁 %s de %s : reçu à %s, sa 1re rencontre ici" if how == "first" else
                                      "🎁 %s de %s : chromatique reçu à %s, permis") % (mon_, name, place))
                elif nuzlocke and mon.order > 0 and not any(pid == p for p in self.zones.get(name, {}).values()) and any(
                        m.met == met and m.order > 0 and p != pid and not m.void and not m.gift for p, m in known.items()):
                    notes.append("%s : 2e capture au même endroit (%s), contraire au Nuzlocke" % (name, species_name(species)))
                linked = self.link(rules, owner, pid) if soullink and not mon.dead else None
                other = self.mons[linked[0]][linked[1]] if linked else None
                if other is not None and other.dead and not other.void:
                    # (Caught into a box, unseen as its pair died: it goes too, as it comes out.)
                    mon.dead = True
                    knock.append((name, pid, "link"))
                    notes.append("🔗 %s de %s tombe avec %s de %s (mort pendant qu'il était au PC)"
                                 % (species_name(species), name, species_name(other.species), linked[0]))
            if nuzlocke and mon.before and not mon.void:
                # (At the first update by the room's rules: a new race's parties are seen first by the
                # default ones, Hub.race_action.)
                mon.dead, mon.void = True, "before"
                knock.append((name, pid, "before"))
                notes.append("🚫 %s de %s : déjà là avant la course, pas une de ses captures, K.O. imposé" % (species_name(species), name))
            gave = self.holders.get((owner, pid), owner)
            if gave != name:
                rivals = teammate(rules, gave) != name
                # (Soul-Link trades a Pokemon only for the one linked to it: the one received must
                # have a link, and it must not be in this party, given in return.)
                linked = self.link(rules, owner, pid)
                if soullink and not mon.void and (rivals or linked is None or linked[1] in here):
                    mon.dead, mon.void = True, "trade"
                    knock.append((name, pid, "trade"))
                    notes.append("🚫 %s de %s passe à %s : au Soul-Link, un Pokémon s'échange seulement contre celui "
                                 "qui lui est lié, K.O. imposé" % (species_name(species), gave, name))
                else:
                    notes.append(("⚠ Échange entre rivaux : %s de %s passe à %s, contraire aux règles (entre coéquipiers seulement)"
                                  if rivals else "🔁 Échange : %s de %s passe à %s") % (species_name(species), gave, name))
            self.holders[(owner, pid)] = name
            fainted = hp == 0 and mon.hp != 0 and not mon.waiting  # (knocked out as it waits, even its last time: no death, no link)
            if soullink and mon.waiting and self.link(rules, owner, pid) is not None:
                # (The teammate's legend came, or their catch out of a box: both go together now.)
                mon.waiting = False
                notes.append(("🌟 %s de %s est lié au légendaire de son coéquipier : utilisable" if mon.gift is True else
                              "🐣 %s de %s est lié au Pokémon de l'œuf de son coéquipier : utilisable" if mon.gift else
                              "🔗 %s de %s retrouve sa paire : utilisable") % (species_name(species), name))
            if fainted and (nuzlocke or hardcore) and not mon.dead:
                mon.dead, mon.hardcore = True, not nuzlocke
                self.died.append((owner, pid))
                notes.append("💀 %s de %s est mort" % (species_name(species), name))
            if fainted and soullink and not mon.void:
                linked = self.link(rules, owner, pid)
                other = self.mons.get(linked[0], {}).get(linked[1]) if linked else None
                if other is not None and other.hp != 0 and not other.dead:
                    # (Dead for good: seen with HP again, in the PC when it was knocked out, it is again.)
                    other.dead, other.hp = nuzlocke, 0 if nuzlocke else other.hp
                    knock.append((self.holders.get(linked, linked[0]), linked[1], "link"))
                    notes.append("🔗 %s de %s tombe avec %s de %s" % (species_name(other.species), linked[0], species_name(species), name))
            if (nuzlocke or mon.hardcore) and not mon.void and hp > 0 and mon.dead and mon.hp == 0 and self.revives.get(name, 0) > 0:
                # (Brought back by one of the wheel's revives, as its game said: alive again.)
                self.revives[name] -= 1
                mon.dead = mon.hardcore = False
                notes.append("💖 %s de %s revient à la vie grâce au Rappel de la roue" % (species_name(species), name))
            if mon.gift and soullink and hp > 0 and not mon.dead and self.link(rules, owner, pid) is None:
                # (A Soul-Link's legend is for both teammates or none: knocked out until the other's comes.)
                if not mon.waiting:
                    notes.append(("🌟 %s de %s attend le légendaire de son coéquipier : K.O. en attendant" if mon.gift is True else
                                  "🐣 %s de %s attend le Pokémon de l'œuf de son coéquipier : K.O. en attendant") % (species_name(species), name))
                mon.waiting = True
                knock.append((name, pid, "legend" if mon.gift is True else "egg"))
            elif soullink and mon.waiting and hp > 0 and not mon.dead and self.link(rules, owner, pid) is None:
                knock.append((name, pid, "wait"))  # (back by a Deuxième chance, its new pair not seen yet: unorphan)
            if (nuzlocke or mon.void or mon.hardcore) and hp > 0 and mon.dead and mon.hp == 0:
                knock.append((name, pid, mon.void or ("hardcore" if mon.hardcore else "dead")))
                notes.append({"catch": "🚫 %s de %s : capture interdite, K.O. imposé à nouveau",
                              "trade": "🚫 %s de %s : échange interdit, K.O. imposé à nouveau",
                              "gift": "🚫 %s de %s : reçu dans une zone déjà faite, K.O. imposé à nouveau",
                              "second": "🔄 %s de %s : perdu par la Deuxième chance, K.O. imposé à nouveau",
                              "lost": "💔 %s de %s : sans paire au Soul-Link, K.O. imposé à nouveau",
                              "before": "🚫 %s de %s : d'avant la course, K.O. imposé à nouveau"}.get(
                                  mon.void, "💀 %s de %s est mort : K.O. imposé dans son jeu") % (species_name(species), name))
            mon.hp = hp
        return notes, knock
