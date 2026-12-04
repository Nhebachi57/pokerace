"""What the players do on their own page during a race (web/player.html): the PokeRace's strategy,
all of it the relay's own, so the same for every DS game.

- The inventory: the tokens the wheel gives (Joker, Sabotage, Échange, Espion, Deuxième chance) and, with the
  mutator's "stock", some of its bonuses (Bouclier, Miroir, Blizzard; a Turbo kept from before it was retired), kept until the player
  uses them from their page.
- The hot potato, passed from page to page until it goes off; the chests, one of three to open; the
  auction, that every player bids on with their game's money.
- With the mutator's switches: at each episode's start a secret mission for each player, a bingo
  grid to make a line of (bingo.py, "missions"), at each end the last one's revenge on the first ("revenge"), bets on the next badge
  and bounties on a rival ("bets").

Hub (server.py) takes these as a mixin: they use its rooms, its effects (Hub._effects), its odds
(Hub._odds), its wheel and its clock.
"""
from __future__ import annotations

import functools
import math
import re
import unicodedata
from dataclasses import dataclass, field

import bingo
import duels
import effects as fx
import games
import race as race_mod
import tms as tms_mod
import megas
import rules as rules_mod
from race import RaceError


def overlay(text: str) -> str:
    """Words for the games' overlay: capitals without accents (as server.overlay_text)."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()

INVENTORY_MAX = 6
TOKENS = {"joker", "sabotage", "swap", "spy", "second", "tm"}     # only ever kept: each used from the page
KEEPABLE = {"shield", "mirror", "rivals_freeze", "speed"}  # kept too with the mutator's "stock" (the Turbo: one kept from before)
POTATO_SECONDS = 60      # of the race running, before the potato goes off
POTATO_GAP = 3           # seconds between two passes
CHOICE_SECONDS = 120     # to open a chest, to choose a revenge: then the relay does
# The auction: 3 min of the race (its time played, so from the next episode's start when it opens
# in a pause), and back to AUCTION_LAST seconds at a bid in its last ones (25 November 2026).
AUCTION_SECONDS = 180
AUCTION_LAST = 15
STAKES = (100, 20000)    # a bet's or a bounty's money, at least and at most
NOT_DRAWN = {"double", "chests", "auction"}  # not for a chest, a mission or a revenge to give (no wheel in a wheel)
# A streak of missions done, one each episode without a miss: the prize's tier this many above the
# player's (2nd in a row: one, 3rd: two), then doubled from the 4th (streak_prize).
STREAK_TIERS = (0, 0, 1, 2)
STREAK_DOUBLED = 4
# The streak's end: the mutator's legend_streak-th mission in a row (4 as it comes, 0: none) gives
# the choice of a legend (of its legend_choices, drawn from the player's game's Pokedex), at the
# level of the player's best Pokemon, to a game that can give one (its caps' "givemon"); the streak
# starts again. It is the only way to a legend: no wheel slot or random event gives one. In a
# Soul-Link it is for both teammates or none (rules.Tracker: its link is the teammate's legend).
STREAK_LEGEND = 4
LEGEND_CHOICES = 3
# The auction's lots.
PRIZES = [
    {"kind": "item", "item": fx.MASTER_BALL, "count": 1, "label": "1 × Master Ball", "hud": "ENCHERE : +1 MASTER BALL"},
    {"kind": "item", "item": fx.RARE_CANDY, "count": 5, "label": "5 × Super Bonbon", "hud": "ENCHERE : +5 SUPER BONBONS"},
    {"kind": "item", "item": fx.MAX_REVIVE, "count": 2, "label": "2 × Rappel Max", "hud": "ENCHERE : +2 RAPPELS MAX"},
    {"kind": "joker", "label": "Joker", "hud": "ENCHERE : UN JOKER"},
    {"kind": "rare", "label": "Rencontre rare", "hud": "ENCHERE : RENCONTRE RARE"},
]
BIKE_JUMP = 16  # tiles between two of a game's states by bike, at most: more is a warp, not a ride (the bingo's steps by bike)
BINGO_RETRY = 10  # seconds between two tries at a player's grid while none can be drawn
LOCAL = frozenset({"weak", "strong", "weaklv", "box", "home", "place", "town"})  # a grid's cells about one run's Pokemon or zones
# The badges that open Fly outside battles, by pair (Platinum's Cobble Badge, the 4th there; the
# Storm Badge; the Jet Badge): the bingo's "town" (come back to a town far away) only before them.
FLY_BADGES = {"CPU": 4, "IPK": 5, "IRB": 6, "IRE": 6}
SURF_RECENT = 2    # episodes since the player last surfed, at most, for the bingo's steps surfing
FAR_TILES = 40      # a town this far from the player at least, for the bingo's "town"
PACE_MINUTES = 5    # of a player's episodes measured at least before the bingo's counts follow their pace
BADGE_DUE = (0.6, 1.1)  # the next badge due in this many episodes, by the player's pace: the bingo's badges
TOWN = re.compile(r" (City|Town)$")  # (a maps' table's town, by its zone's English name)
REDO_WAIT = 12  # seconds after a Soul-Link zone first battle before its catch is looked for in the party (Strategy._redo_ends): a game holds its party up to 10 s after a wheel revive (MpGame::ArmedFrames)


@functools.lru_cache(maxsize=None)
def _center_towns(maps: str | None) -> frozenset:
    """The towns with a Pokemon Center in a pair's maps' table (none known in Black and White's:
    each of their buildings is "<Town> Inside")."""
    return frozenset(z.split(" Pokémon Center")[0] for z in rules_mod.zones(maps) if " Pokémon Center" in z)


@dataclass
class Plays:
    """A room's strategy, for the race (a reset starts it again)."""
    inventory: dict = field(default_factory=dict)  # name -> [{"id", "kind", "label", "effect"}]
    potato: dict | None = None                    # {"holder", "left" (seconds of the race running), "passed" (hub clock)}
    chests: dict = field(default_factory=dict)    # name -> until (hub clock)
    revenge: dict | None = None                   # {"by", "target", "options" (slot indices), "until"}
    auction: dict | None = None                   # {"by", "prize", "bids": {name: money}, "until"}
    missions: dict = field(default_factory=dict)  # name -> {"kind": "bingo", "text", "episode", "cells", "start", "got", "done"}
    wild: dict = field(default_factory=dict)      # name -> {"zones": {zone: True}, "met": {personality: zone}, "bike", "surf", "towns": {zone: True}}: the bingo's
    tally: dict = field(default_factory=dict)     # name -> this episode's counts for their pace: {"episode", "left" (seconds, at the first), kind: n}
    pace: dict = field(default_factory=dict)      # name -> {"minutes", kind: n}: their counts over the episodes before (bingo.PACED)
    badge_times: dict = field(default_factory=dict)  # name -> the race's played seconds at each badge won (the bingo's next badge)
    streaks: dict = field(default_factory=dict)   # name -> their missions done in a row (one an episode)
    legends: dict = field(default_factory=dict)   # name -> {"options": [species], "level"}: a streak's legend to choose
    stones: dict = field(default_factory=dict)    # name -> {"options": [item], "left"}: a badge's Mega Stone to choose (megas.py)
    stones_given: dict = field(default_factory=dict)  # name -> [item]: the Mega Stones they chose
    bets: dict = field(default_factory=dict)      # name -> {"on", "amount"}: the next badge's
    badges: dict = field(default_factory=dict)    # name -> their badges last seen (the bets' next badge)
    bounties: dict = field(default_factory=dict)  # name -> {"target", "amount", "episode"}
    spies: dict = field(default_factory=dict)     # name -> {"target", "until" (on Race.elapsed)}
    eggs: dict = field(default_factory=dict)      # name -> [{"rarity", "species", "left" (steps), "pair"}]: eggs.py
    next_id: int = 1


class Strategy:
    """Hub's part for the player page's strategy (see the module's words)."""

    # --- the room's players

    @staticmethod
    def _rivals(room, player) -> list:
        mate = rules_mod.teammate(room.rules, player.name)
        return [p for p in room.players.values() if p is not player and p.name != mate]

    def _rival(self, room, player, name):
        """The rival a player chose on their page (not themselves, nor their teammate)."""
        found = [p for p in self._rivals(room, player) if isinstance(name, str) and p.name == name.strip().upper()]
        if not found:
            raise RaceError("choose a rival in the room")
        return found[0]

    @staticmethod
    def _advance(p) -> tuple:
        """How far ahead a player is: their story's progress, then badges, then their team's levels."""
        return (p.state.get("progress", -1), p.state.get("badges", 0), sum(m[1] for m in p.party if not m[5]))

    def _drawn(self, room, player, bonus: bool, but=NOT_DRAWN, base: list | None = None) -> int | None:
        """A slot of the wheel's, a bonus or a malus, as the player's wheel would draw it (with
        `base`, its weights instead of the wheel's: a mission's, Hub.mission_odds)."""
        odds = [w if fx.SLOTS[i][0] == bonus and fx.effect(i, None)["kind"] not in but else 0
                for i, w in enumerate(self._odds(room, player, base))]
        return fx.pick_index(odds, self.rng) if any(odds) else None

    def _money(self, player, amount) -> int:
        """Money a player stakes from their game (a bet, a bounty, a bid): what they have, and a
        game that can take it."""
        if isinstance(amount, bool) or not isinstance(amount, int) or not STAKES[0] <= amount <= STAKES[1]:
            raise RaceError("from %d to %d P$" % STAKES)
        if "money" not in (player.caps if player.caps is not None else fx.LEGACY_KINDS) or "money" not in player.state:
            raise RaceError("your game does not say its money")
        if amount > player.state["money"]:
            raise RaceError("not that much money")
        return amount

    def _pay(self, player, amount: int, hud: str) -> list:
        """Money to (or from) a player's game, as no bonus or malus (no shield, mirror or bounty)."""
        return self._effects(player, {"kind": "money", "amount": amount, "hud": hud})

    # --- the inventory

    def _keep(self, room, player, effect: dict) -> list | None:
        """A bonus kept for later, in the player's inventory (the tokens always; Bouclier, Miroir,
        Blizzard with the mutator's "stock"), or None to have it now."""
        kind = effect.get("kind")
        if effect.get("kept") or not (kind in TOKENS or (kind in KEEPABLE and effect.get("bonus") is True and room.rules["stock"])):
            return None
        items = room.plays.inventory.setdefault(player.name, [])
        label = effect.get("label", kind)
        if len(items) >= INVENTORY_MAX:
            if kind not in TOKENS:
                return None
            room.note(player.name, "🎒 Inventaire de %s plein : « %s » perdu" % (player.name, label), "wheel")
            return self._effects(player, {"kind": "note", "hud": "INVENTAIRE PLEIN : BONUS PERDU"})
        items.append({"id": room.plays.next_id, "kind": kind, "label": label, "effect": {k: v for k, v in effect.items() if k != "info"}})
        room.plays.next_id += 1
        room.note(player.name, "🎒 %s garde « %s » pour plus tard" % (player.name, label), "wheel")
        return self._effects(player, {"kind": "note", "hud": "BONUS GARDE : " + effect.get("hud", "").replace("BONUS", "").strip(" :")[:24],
                                      "hint": "A UTILISER SUR TA PAGE JOUEUR"})

    def _take(self, room, player, kind: str | None = None, item_id=None) -> dict:
        """An item of the player's inventory, taken out of it (by its id, or the first of a kind)."""
        items = room.plays.inventory.get(player.name, [])
        found = [it for it in items if it["id"] == item_id or (item_id is None and it["kind"] == kind)]
        if not found:
            raise RaceError("not in your inventory")
        items.remove(found[0])
        return found[0]

    def play(self, room_code, name, body: dict) -> list:
        """What a player does on their page (/player/play): {"action", ...}."""
        room = self._existing(room_code)
        player = self._player(room, name)
        handler = {"use": self._use, "joker": self._joker, "swap": self._swap, "pass": self._pass_potato,
                   "chest": self._open_chest, "revenge": self._take_revenge, "bid": self._bid, "bet": self._bet,
                   "bounty": self._bounty, "legend": self._take_legend,
                   "stone": self._take_stone}.get(body.get("action"))
        if handler is None:
            raise RaceError("no such play")
        return handler(room, player, body)

    def _use(self, room, player, body: dict) -> list:
        """An item of the inventory used: a kept bonus now, a Sabotage or an Espion on a rival."""
        items = room.plays.inventory.get(player.name, [])
        item = next((it for it in items if it["id"] == body.get("item")), None)
        if item is None:
            raise RaceError("not in your inventory")
        if item["kind"] in ("joker", "swap"):
            raise RaceError("used while the wheels turn")
        if item["kind"] == "sabotage":
            target = self._rival(room, player, body.get("target"))
            slot = self._drawn(room, target, bonus=False)
            if slot is None:
                raise RaceError("no malus for this rival")
            self._take(room, player, item_id=item["id"])
            effect = {**self._prize(slot, target), "by": player.name, "src": overlay("SABOTAGE DE " + player.name)}
            room.note(player.name, "🗡 Sabotage de %s sur %s : %s" % (player.name, target.name, effect["label"]), "wheel")
            return self._effects(target, effect)
        if item["kind"] == "second":
            out = self._second_chance(room, player, body.get("shiny") is True)
            self._take(room, player, item_id=item["id"])
            return out
        if item["kind"] == "tm":
            return self._use_tm(room, player, item, body.get("tm"))
        if item["kind"] == "spy":
            target = self._rival(room, player, body.get("target"))
            self._take(room, player, item_id=item["id"])
            room.plays.spies[player.name] = {"target": target.name, "until": room.race.elapsed() + room.race.duration}
            room.note(player.name, "🕵 %s espionne un adversaire pendant 1 épisode" % player.name, "wheel")
            return []
        self._take(room, player, item_id=item["id"])
        room.note(player.name, "▶ %s utilise « %s »" % (player.name, item["label"]), "wheel")
        return self._effects(player, {**item["effect"], "kept": True, "src": "TON BONUS GARDE (PAGE JOUEUR)"})

    def _use_tm(self, room, player, item: dict, tm) -> list:
        """The TM machine: TM number `tm` of the player's game (1 to 95, never an HM) in their Bag."""
        if not player.tms:
            raise RaceError("your game has not said its TMs")
        if isinstance(tm, bool) or not isinstance(tm, int) or not 1 <= tm <= len(player.tms):
            raise RaceError("no such TM")
        self._take(room, player, item_id=item["id"])
        label = tms_mod.label(tm, player.tms[tm - 1])
        room.note(player.name, "💿 %s prend la %s (machine à CT)" % (player.name, label), "wheel")
        return self._effects(player, {"kind": "item", "item": tms_mod.item(tm), "count": 1, "bonus": True, "kept": True,
                                      "label": label, "hud": overlay("BONUS " + label)[:40], "hint": "DANS TON SAC : POCHE CT",
                                      "src": "MACHINE A CT (PAGE JOUEUR)"})

    # --- the Deuxième chance (a Nuzlocke's: rules.Tracker.second_chance)

    def _second_zone(self, room, player) -> str | None:
        """The zone a player's Deuxième chance is for: the one their game is in (in a town's
        building with nothing done in it, the town, where a Pokemon given there counts)."""
        if "map" not in player.state:
            return None
        maps = self._maps(room)
        here, town = rules_mod.zone(player.state["map"], maps), rules_mod.town_zone(player.state["map"], maps)
        done = lambda z: any(v is not None for v in room.tracker.done_here(player.name, z).values())
        return here if done(here) or not done(town) else town

    def _second_view(self, room, player) -> dict | None:
        """What a player's Deuxième chance would undo where they are, for their page: the zone, and
        for their catch there and their shiny, whether it dies ("dies"), was missed or is dead."""
        where = self._second_zone(room, player)
        if where is None:
            return None
        mons = room.tracker.mons.get(player.name, {})

        def fate(pid):
            mon = mons.get(pid)
            if pid is None or mon is None:
                return None if pid is None else {"fate": "missed"}
            return {"name": rules_mod.species_name(mon.species), "fate": "dead" if mon.dead or mon.void else "dies"}
        done = room.tracker.done_here(player.name, where)
        view = {"zone": rules_mod.zone_name(where), "normal": fate(done["normal"]), "shiny": fate(done["shiny"])}
        mate = rules_mod.teammate(room.rules, player.name) if room.rules["mode"] in rules_mod.SOULLINK else None
        back = room.tracker.orphan(mate, where)
        if back is not None and view["normal"]:
            view["normal"]["back"] = "%s de %s" % (rules_mod.species_name(room.tracker.mons[mate][back].species), mate)
        if room.tracker.refused(mate, where) is not None and view["normal"]:
            view["normal"]["reopen"] = mate
        return view

    def _second_chance(self, room, player, shiny: bool) -> list:
        """The Deuxième chance used: the player's catch in the zone their game is in undone (its
        first encounter, or with `shiny` its shiny there), to make again. The Pokemon caught there is
        knocked out for good in the game that has it, with no death: in a Soul-Link no link falls
        with it, and the teammate's linked one goes with the next catch there."""
        if room.rules["mode"] not in rules_mod.NUZLOCKE:
            raise RaceError("only in a Nuzlocke")
        where = self._second_zone(room, player)
        if where is None:
            raise RaceError("your game does not say where you are")
        pid = room.tracker.done_here(player.name, where)["shiny" if shiny else "normal"]
        if pid is None:
            raise RaceError("no shiny done here" if shiny else "nothing done here")
        linked = room.tracker.link(room.rules, player.name, pid) if room.rules["mode"] in rules_mod.SOULLINK else None
        mon = room.tracker.second_chance(player.name, where, shiny)
        place, what = rules_mod.zone_name(where), "son chromatique" if shiny else "sa capture"
        again = "UN AUTRE CHROMATIQUE PERMIS ICI" if shiny else "TU PEUX CAPTURER A NOUVEAU ICI"
        out = []
        if mon is None:
            was = room.tracker.mons.get(player.name, {}).get(pid)
            room.note(player.name, "🔄 Deuxième chance de %s à %s : %s %s, rien ne meurt ; une nouvelle capture y est permise"
                      % (player.name, place, what, "était déjà mort" if was else "était ratée"), "rule")
            out += self._effects(player, {"kind": "note", "hud": "DEUXIEME CHANCE : ZONE ROUVERTE", "hint": again})
        else:
            name = rules_mod.species_name(mon.species)
            room.note(player.name, "🔄 Deuxième chance de %s à %s : %s, %s d'ici, meurt ; une nouvelle capture y est permise"
                      % (player.name, place, name, what), "rule")
            held = self._ko_held(room, player.name, pid, {"hud": overlay("DEUXIEME CHANCE : %s K.O." % name), "hint": again})
            if not held:
                mon.hp = 0  # (in a box: knocked out as it comes out, rules.Tracker.update)
            out += held
            if room.tracker.holders.get((player.name, pid), player.name) != player.name:
                out += self._effects(player, {"kind": "note", "hud": "DEUXIEME CHANCE : ZONE ROUVERTE", "hint": again})
        if linked and linked[1] in room.tracker.mons.get(linked[0], {}):
            room.note(player.name, "🔗 %s de %s reste en vie : %s" % (
                rules_mod.species_name(room.tracker.mons[linked[0]][linked[1]].species), linked[0],
                "lié à %s" % ("la prochaine capture de %s ici" % player.name if not shiny else "une autre capture de %s" % player.name)), "rule")
        mate = rules_mod.teammate(room.rules, player.name) if room.rules["mode"] in rules_mod.SOULLINK else None
        reopened = where not in room.tracker.zones.get(player.name, {})
        back = room.tracker.unorphan(mate, where) if reopened else None
        if reopened and room.tracker.reopen(mate, where) is not None:
            # (Refused there for the player's missed first encounter: the two to make again, together.)
            room.note(mate, "🔓 %s rouverte pour %s aussi : sa 1re rencontre là, refusée par le raté de %s, est à refaire"
                      % (place, mate, player.name), "rule")
            for target in (p for p in room.players.values() if p.name == mate):
                out += self._effects(target, {"kind": "note", "hud": "SOUL-LINK : ZONE ROUVERTE",
                                              "hint": overlay("TU PEUX CAPTURER A NOUVEAU : %s" % place)}) + self._catch_here(room, target)
        if back is not None:
            # (Dead for this zone's missed first encounter only: the new one there is its pair.)
            species = rules_mod.species_name(room.tracker.mons[mate][back].species)
            room.note(mate, "💖 %s de %s revient, K.O. en attendant : la Deuxième chance de %s à %s lui redonne une paire "
                      "(mort à nouveau si elle est ratée)" % (species, mate, player.name, place), "rule")
            for target in (p for p in room.players.values() if p.name == mate):
                out += self._effects(target, {"kind": "note", "hud": overlay("SOUL-LINK : %s REVIENT" % species),
                                              "hint": overlay("IL ATTEND LA CAPTURE DE %s" % player.name)})
        return out + self._catch_here(room, player)

    def _ko_held(self, room, owner: str, pid: int, effect: dict) -> list:
        """A Pokemon knocked out in the game whose party has it now (none when it is in a box: its
        knock-out comes as it comes out, rules.Tracker.update)."""
        holder, out = room.tracker.holders.get((owner, pid), owner), []
        for target in (p for p in room.players.values() if p.name == holder and any(len(m) >= 8 and m[6] == pid for m in p.party)):
            out += self._effects(target, {**effect, "kind": "ko", "pid": pid})
        return out

    def _redo_ends(self, room, now: float) -> list:
        """The battles of a Soul-Link's zone first encounters (the Deuxième chance's too), a few
        seconds over (Hub.update): the teammate's Pokemon linked in that zone dies when the catch
        was missed (rules.Tracker.redo_end); no time limit, the battle is judged once it is over."""
        out = []
        for player in room.players.values():
            if not player.redo_at or now < player.redo_at:
                continue
            player.redo_at = 0.0
            for owner, pid, where in room.tracker.redo_end(room.rules, player.name, len(player.party) >= 6):
                mon, place = rules_mod.species_name(room.tracker.mons[owner][pid].species), rules_mod.zone_name(where)
                other = rules_mod.teammate(room.rules, owner)  # (whose catch there is missed)
                room.note(owner, "💀 %s de %s meurt : %s a raté sa capture à %s, plus de paire possible"
                          % (mon, owner, other, place), "rule")
                out += self._ko_held(room, owner, pid, {"hud": overlay("SOUL-LINK : %s MORT" % mon),
                                                        "hint": overlay("%s A RATE SA CAPTURE" % other)})
        return out

    # --- while the wheels turn: the Joker, the swap

    def _turning(self, room, name: str):
        """A player's wheel still turning (its effects not given yet), or None."""
        return next((p for p in self.pending if p.room == room.code and p.player == name), None)

    @staticmethod
    def _joker_may_save(room, name: str, effects: list) -> bool:
        """Whether a player's turning wheel could still be saved by their Joker: it stops on a malus
        and they hold one (then their game says so and the organiser's click lets it turn on)."""
        return bool(effects) and effects[0].get("bonus") is False and \
            any(it["kind"] == "joker" for it in room.plays.inventory.get(name, []))

    def _joker(self, room, player, body: dict) -> list:
        """The Joker: the player's wheel, about to stop on a malus, turns again."""
        turning = self._turning(room, player.name)
        if turning is None or not turning.effects or turning.effects[0].get("bonus") is not False:
            raise RaceError("no malus turning for you")
        self._take(room, player, kind="joker")
        self.pending.remove(turning)
        room.note(player.name, "🃏 %s joue son Joker : sa roue tourne à nouveau" % player.name, "wheel")
        return self.wheel(room.code, player.name, src="JOKER : ROUE RELANCEE")[1]

    def _swap(self, room, player, body: dict) -> list:
        """The swap: the player's wheel's result for a rival's, both still turning."""
        target = self._rival(room, player, body.get("target"))
        mine, theirs = self._turning(room, player.name), self._turning(room, target.name)
        if mine is None or theirs is None:
            raise RaceError("both wheels must be turning")
        self._take(room, player, kind="swap")
        mine.effects, theirs.effects = theirs.effects, mine.effects
        mine.note, theirs.note = theirs.note + " (échangé)", mine.note + " (échangé)"
        mine.effects = [{**e, "src": overlay("ROUE ECHANGEE AVEC " + target.name)} for e in mine.effects]
        theirs.effects = [{**e, "src": overlay("ROUE ECHANGEE PAR " + player.name)} for e in theirs.effects]
        room.note(player.name, "🔀 %s échange sa roue avec celle de %s" % (player.name, target.name), "wheel")
        return []

    # --- the hot potato, the chests, the auction (from their slots: Hub._effects)

    def _potato_to(self, room, player) -> None:
        """The hot potato on a player's page (one in the room at a time: a new one is the same)."""
        if room.plays.potato is None:
            room.plays.potato = {"holder": player.name, "left": POTATO_SECONDS, "passed": 0.0}
        room.plays.potato["holder"] = player.name
        room.note(player.name, "💣 Patate chaude pour %s : à passer vite (page Joueur) !" % player.name, "wheel")

    def _pass_potato(self, room, player, body: dict) -> list:
        potato = room.plays.potato
        if potato is None or potato["holder"] != player.name:
            raise RaceError("you do not hold the potato")
        if self.clock() - potato["passed"] < POTATO_GAP:
            raise RaceError("wait a moment")
        target = self._rival(room, player, body.get("target"))
        potato["holder"], potato["passed"], potato["from"] = target.name, self.clock(), player.name
        room.note(player.name, "💣 %s passe la patate chaude à %s (%d s)" % (player.name, target.name, round(potato["left"])), "wheel")
        return self._effects(target, {"kind": "note", "hud": "PATATE CHAUDE DE " + player.name, "hint": "PASSE-LA VITE SUR TA PAGE"})

    def _chests_for(self, room, player) -> None:
        room.plays.chests[player.name] = self.clock() + CHOICE_SECONDS
        room.note(player.name, "🎁 %s a 3 coffres à ouvrir (page Joueur)" % player.name, "wheel")

    def _open_chest(self, room, player, body: dict, pick=None) -> list:
        """A chest opened (0 to 2): a big bonus (doubled), a small one or a malus, shuffled."""
        pick = body.get("pick") if pick is None else pick
        if player.name not in room.plays.chests:
            raise RaceError("no chests for you")
        if isinstance(pick, bool) or pick not in (0, 1, 2):
            raise RaceError("a chest from 0 to 2")
        del room.plays.chests[player.name]
        inside = [("gros bonus", self._drawn(room, player, True), True), ("petit bonus", self._drawn(room, player, True), False),
                  ("malus", self._drawn(room, player, False), False)]
        self.rng.shuffle(inside)
        what, slot, big = inside[pick]
        if slot is None:
            room.note(player.name, "🎁 %s ouvre le coffre %d : vide" % (player.name, pick + 1), "wheel")
            return []
        effect = self._prize(slot, player)
        effect = self._capped(room, fx.doubled(effect)) if big else effect
        room.note(player.name, "🎁 %s ouvre le coffre %d : %s, %s" % (player.name, pick + 1, what, effect["label"]), "wheel")
        return self._effects(player, {**effect, "src": "COFFRE %d" % (pick + 1)})

    def _open_auction(self, room, player) -> list:
        """An auction for every player's page, from a player's slot (one at a time): 3 min of the
        race's time, from now if it runs, else from the next episode's start."""
        if room.plays.auction is not None:
            room.note(player.name, "🔨 Une enchère est déjà en cours", "wheel")
            return []
        prize = self._capped(room, {**self.rng.choice(PRIZES), "bonus": True})
        running = room.race.state == race_mod.RUNNING
        room.plays.auction = {"by": player.name, "prize": prize, "bids": {}, "until": room.race.elapsed() + AUCTION_SECONDS, "on": running}
        room.note(player.name, "🔨 Enchère ouverte par %s : %s (3 min de course%s, page Joueur)"
                  % (player.name, prize["label"], "" if running else " dès le début de l'épisode suivant"), "wheel", everyone=True)
        hint = "3 MIN : MISE SUR TA PAGE JOUEUR" if running else "MISES AU DEBUT DE L EPISODE SUIVANT"
        return self._auction_news(room, "ENCHERE : " + overlay(prize["label"])[:28], hint, but=player)

    def _auction_news(self, room, hud: str, hint: str, but=None) -> list:
        """A line in every game (but `but`'s) about the auction."""
        out = []
        for other in room.players.values():
            if other is not but:
                out += self._effects(other, {"kind": "note", "hud": hud[:40], "hint": hint[:40]})
        return out

    def _bid(self, room, player, body: dict) -> list:
        auction = room.plays.auction
        if auction is None:
            raise RaceError("no auction")
        if room.race.state != race_mod.RUNNING:
            raise RaceError("the auction runs with the race")
        amount = self._money(player, body.get("amount"))
        if amount <= max(auction["bids"].values(), default=0):
            raise RaceError("bid more than the best")
        before = auction["bids"].get(player.name)
        auction["bids"][player.name] = amount
        now = room.race.elapsed()
        late = auction["until"] - now < AUCTION_LAST
        if late:  # (no last-second bid: the others get AUCTION_LAST seconds to answer it)
            auction["until"] = now + AUCTION_LAST
        room.note(player.name, "🔨 %s %s %d P$%s" % (player.name, "monte sa mise à" if before else "mise", amount,
                                                     " : chrono remis à %d s" % AUCTION_LAST if late else ""), "wheel", everyone=True)
        hint = ("CHRONO REMIS A %d S" % AUCTION_LAST) if late else "LOT : " + overlay(auction["prize"]["label"])
        return self._auction_news(room, "ENCHERE : %s %s %d" % (overlay(player.name), "MONTE A" if before else "MISE", amount), hint)

    # --- the bets and the bounties

    def _bet(self, room, player, body: dict) -> list:
        """A bet on who wins the next badge: the pot shared by those who bet on them."""
        if not room.rules["bets"]:
            raise RaceError("no bets in this race")
        if not self._bets_open(room):
            raise RaceError("bets need three sides")
        if player.name in room.plays.bets:
            raise RaceError("one bet a badge")
        on = [p for p in room.players.values() if isinstance(body.get("on"), str) and p.name == body["on"].strip().upper()]
        if not on:
            raise RaceError("bet on a player in the room")
        amount = self._money(player, body.get("amount"))
        room.plays.bets[player.name] = {"on": on[0].name, "amount": amount}
        room.note(player.name, "🎲 %s parie %d P$ sur %s pour le prochain badge" % (player.name, amount, on[0].name), "wheel")
        return self._pay(player, -amount, "PARI : -%d ARGENT" % amount)

    @staticmethod
    def _bets_open(room) -> bool:
        """Bets and bounties only where three sides at least race (1v1, three players or more): with
        two, the next badge is one side's or the other's (asked on 6 November 2026), and a side
        would lay a bounty and send the rival its own maluses to cash it."""
        return bool(room.rules["bets"]) and room.rules["format"] != "2v2" and len(room.players) >= 3

    def _bounty(self, room, player, body: dict) -> list:
        """A bounty on a rival: twice the money if they take a malus (not one of the bounty's own
        side: _bounty_hit) or lose a duel this episode."""
        if not room.rules["bets"]:
            raise RaceError("no bounties in this race")
        if not self._bets_open(room):
            raise RaceError("bounties need three sides")
        if player.name in room.plays.bounties:
            raise RaceError("one bounty at a time")
        target = self._rival(room, player, body.get("target"))
        amount = self._money(player, body.get("amount"))
        room.plays.bounties[player.name] = {"target": target.name, "amount": amount, "episode": room.race.episode}
        room.note(player.name, "💰 %s met une prime de %d P$ sur %s (jusqu'à la fin de l'épisode)" % (player.name, amount, target.name), "wheel")
        return self._pay(player, -amount, "PRIME : -%d ARGENT" % amount)

    def _bounty_hit(self, room, name: str, cause: str | None = None) -> list:
        """A malus landed on a player, or they lost a duel: the bounties on them paid twice over, but
        for one whose malus came from the bounty's own side (`cause`: who sent it, the duel's
        winner): that one stays as it was."""
        out = []
        for by, bounty in list(room.plays.bounties.items()):
            if bounty["target"] != name:
                continue
            if cause and (cause == by or rules_mod.teammate(room.rules, by) == cause):
                room.note(by, "💰 Prime de %s sur %s : pas pour un malus de son camp" % (by, name), "wheel")
                continue
            del room.plays.bounties[by]
            hunter = next((p for p in room.players.values() if p.name == by), None)
            room.note(by, "💰 Prime touchée : %s gagne %d P$ sur %s" % (by, 2 * bounty["amount"], name), "wheel")
            if hunter is not None:
                out += self._pay(hunter, 2 * bounty["amount"], "PRIME TOUCHEE +%d ARGENT" % (2 * bounty["amount"]))
        return out

    # --- the revenge

    def _take_revenge(self, room, player, body: dict, pick=None) -> list:
        """The last one's revenge: the malus they chose (of three) for the first."""
        revenge = room.plays.revenge
        if revenge is None or revenge["by"] != player.name:
            raise RaceError("no revenge for you")
        pick = body.get("pick") if pick is None else pick
        if isinstance(pick, bool) or not isinstance(pick, int) or not 0 <= pick < len(revenge["options"]):
            raise RaceError("choose one of the maluses")
        room.plays.revenge = None
        target = next((p for p in room.players.values() if p.name == revenge["target"]), None)
        if target is None:
            return []
        duel = revenge.get("why") == "duel"
        effect = {**self._prize(revenge["options"][pick], target), "by": player.name,
                  "src": overlay(("DUEL GAGNE PAR " if duel else "VENGEANCE DE ") + player.name)}
        what = "Duel gagné par %s : malus de %s" if duel else "Vengeance de %s sur %s"
        room.note(player.name, "⚔ %s : %s" % (what % (player.name, target.name), effect["label"]), "wheel")
        return self._effects(target, effect)

    def _duel_prize(self, room, winner: str, loser: str) -> list:
        """A duel's stake (duels.STAKE): one of the loser's kept bonuses to the winner, at random; with
        none kept, the loser's malus of three, the winner's choice on their page (the revenge's, its
        "why" the duel's), or one at random while a revenge is being chosen already."""
        by_name = {p.name: p for p in room.players.values()}
        items = room.plays.inventory.get(loser, [])
        if items:
            item = items.pop(self.rng.randrange(len(items)))
            mine = room.plays.inventory.setdefault(winner, [])
            kept = len(mine) < INVENTORY_MAX
            if kept:
                mine.append(item)
            room.note(winner, "⚔ %s bat %s et lui prend « %s »%s" % (winner, loser, item["label"], "" if kept else " (inventaire plein : perdu)"), "wheel")
            what = overlay(item["label"].split(" :")[0])[:28]
            out = self._effects(by_name[winner], {"kind": "note", "hud": overlay("DUEL GAGNE : BONUS PRIS A " + loser),
                                                  "hint": what}) if winner in by_name else []
            return out + (self._effects(by_name[loser], {"kind": "note", "hud": overlay("DUEL PERDU : BONUS PRIS PAR " + winner),
                                                         "hint": what}) if loser in by_name else [])
        target = by_name.get(loser)
        maluses = [i for i, w in enumerate(self._odds(room, target)) if w > 0 and not fx.SLOTS[i][0]] if target else []
        if not maluses:
            room.note(winner, "⚔ %s bat %s" % (winner, loser), "wheel")
            return []
        options = self.rng.sample(maluses, min(3, len(maluses)))
        if room.plays.revenge is not None or winner not in by_name:
            effect = {**self._prize(self.rng.choice(options), target), "by": winner, "src": overlay("DUEL GAGNE PAR " + winner)}
            room.note(winner, "⚔ Duel gagné par %s : malus de %s : %s" % (winner, loser, effect["label"]), "wheel")
            return self._effects(target, effect)
        room.plays.revenge = {"by": winner, "target": loser, "options": options, "until": self.clock() + CHOICE_SECONDS, "why": "duel"}
        room.note(winner, "⚔ %s bat %s et choisit son malus (page Joueur)" % (winner, loser), "wheel")
        return self._effects(by_name[winner], {"kind": "note", "hud": overlay("DUEL GAGNE CONTRE " + loser), "hint": "CHOISIS SON MALUS SUR TA PAGE JOUEUR"}) + \
            self._effects(target, {"kind": "note", "hud": overlay("DUEL PERDU CONTRE " + winner), "hint": "LE GAGNANT CHOISIT TON MALUS"})

    def _start_revenge(self, room) -> list:
        """At an episode's end, the least advanced player chooses the most advanced one's malus."""
        players = list(room.players.values())
        if len(players) < 2:
            return []
        first, last = max(players, key=self._advance), min(players, key=self._advance)
        if self._advance(first) == self._advance(last) or rules_mod.teammate(room.rules, first.name) == last.name:
            return []
        maluses = [i for i, w in enumerate(self._odds(room, first)) if w > 0 and not fx.SLOTS[i][0]]
        if not maluses:
            return []
        options = self.rng.sample(maluses, min(3, len(maluses)))
        room.plays.revenge = {"by": last.name, "target": first.name, "options": options, "until": self.clock() + CHOICE_SECONDS}
        room.note(last.name, "⚔ Vengeance : %s choisit le malus de %s (page Joueur)" % (last.name, first.name), "wheel")
        return self._effects(last, {"kind": "note", "hud": "VENGEANCE SUR " + first.name, "hint": "CHOISIS SON MALUS SUR TA PAGE",
                                    "src": "TU ES LE MOINS AVANCE"})

    # --- the missions

    def _assign_missions(self, room) -> None:
        """A secret mission, a bingo grid, for each player who has none for this episode yet."""
        if not room.rules["missions"] or room.race.episode < 1:
            return
        missions, episode = room.plays.missions, room.race.episode
        waiting = []
        for p in room.players.values():
            mine = missions.get(p.name)
            if mine is not None and mine["episode"] == episode:
                continue
            # (A streak breaks with a mission missed, or an episode with none: away, or none to give.)
            if mine is None or not mine["done"] or mine["episode"] != episode - 1:
                room.plays.streaks.pop(p.name, None)
            waiting.append(p)
        now = self.clock()
        for p in waiting:
            # (None to give yet, the reach worked out again only every BINGO_RETRY s: tile by tile, slow.)
            if now - self.bingo_tries.get((room.code, p.name), now - BINGO_RETRY) < BINGO_RETRY:
                continue
            mission = self._draw_mission(room, p)
            if mission is None:
                self.bingo_tries[(room.code, p.name)] = now
            else:
                missions[p.name] = {**mission, "episode": episode, "done": False}

    def _draw_mission(self, room, p) -> dict | None:
        """A player's bingo grid (their 2v2 teammate's, when they have one this episode), its
        objectives those the whole team can do (bingo.options), or None when too few can:
        {"kind", "text", "cells", "start", "got"}."""
        mate = self._bingo_mate(room, p)
        team = [p] + ([mate] if mate else [])
        facts = [self._bingo_facts(room, x, team) for x in team]
        theirs = room.plays.missions.get(mate.name) if mate else None
        if theirs is not None and theirs["episode"] == room.race.episode and theirs["start"]["mate"] == p.name:
            cells = theirs["cells"]
        else:
            cells = bingo.grid(self.rng, bingo.options(facts))
            if cells is None:
                return None
        text = "Fais une ligne de 4 cases (ligne, colonne ou diagonale) avant la fin de l'épisode"
        if mate:
            text += " ; %s doit en faire une aussi dans son jeu, n'importe laquelle" % mate.name
        mine = facts[0]
        start = {"mate": mate.name if mate else None, "weak": mine["weak"], "strong": mine["strong"], "box": mine["box"], "home": mine["home"],
                 "theirs": [m[6] for m in mate.party if len(m) >= 8] if mate else [], "details": mine["details"]}
        got = bingo.fresh()
        got["up"] = [m[6] for m in p.party if len(m) >= 8 and not m[5] and m[2] > 0]  # (a K.O. from these: one falling)
        got["seen_lv"] = {m[6]: m[1] for m in p.party if len(m) >= 8 and not m[5]}
        return {"kind": "bingo", "text": text, "cells": cells, "start": start, "got": got}

    @staticmethod
    def _bingo_mate(room, p):
        """A 2v2 player's teammate, if they are in the room: their grid is the same."""
        name = rules_mod.teammate(room.rules, p.name) if room.rules["format"] == "2v2" else None
        return next((x for x in room.players.values() if x.name == name), None)

    def _bingo_facts(self, room, p, team: list) -> dict:
        """What a player's grid may ask of them (bingo.options's facts), with whom it is about: the
        weakest and the strongest of the party ("weak", "strong"), their own Pokemon out of it
        ("box"), the party's caught in a zone to come back to ("home"), by personality; and the
        page's words on them ("details"). The zones they have been to: their wild battles the relay
        saw, and the Nuzlocke's first encounters (Tracker.zones, kept from the race's start)."""
        maps, seen = self._maps(room), room.plays.wild.get(p.name, {})
        safe = bingo.SAFE.get(maps, ())
        here = rules_mod.zone(p.state["map"], maps) if "map" in p.state else None
        nearby = self._distances(room, p, self._reached(room, p))
        near = {rules_mod.zone(cell, maps) for cell in nearby}
        firsts = room.tracker.zones.get(p.name, {})
        places = {z for z in (set(seen.get("zones", ())) | set(firsts)) & near if z != here and rules_mod.zone_name(z) in safe}
        # (Here: wild Pokemon on foot, by SAFE, or seen fought on foot.)
        here_ok = here is not None and (here in seen.get("zones", ()) or rules_mod.zone_name(here) in safe)
        fit = [m for m in p.party if len(m) >= 8 and not m[5] and m[2] > 0]
        party = {m[6] for m in p.party if len(m) >= 8}
        eggs = set(room.tracker.eggs.get(p.name, ()))
        box = [pid for pid, m in room.tracker.mons.get(p.name, {}).items() if pid not in party | eggs and not m.dead and not m.void]
        weak = min(fit, key=lambda m: m[1]) if len(fit) >= 2 else None
        strong = max(fit, key=lambda m: m[1]) if len(fit) >= 2 else None
        met = {**{pid: z for z, pid in firsts.items()}, **seen.get("met", {})}
        home = {m[6]: met[m[6]] for m in fit if met.get(m[6]) in places}
        mate = next((x for x in team if x is not p), None)
        name = rules_mod.species_name
        details = {"weak": "le tien : " + name(weak[0]) if weak else "", "strong": "le tien : " + name(strong[0]) if strong else "",
                   "weaklv": "le tien : " + name(weak[0]) if weak else "",
                   "home": " · ".join("%s : %s" % (name(m[0]), rules_mod.zone_name(home[m[6]])) for m in fit if m[6] in home),
                   "noko": "cochée à la fin de l'épisode s'il n'y en a eu aucun"}
        # (Come back to a town far away: before Fly only, asked by the player.)
        fam, far = games.family(p.game), set()
        if fam and p.state.get("badges", 0) < FLY_BADGES.get(fam.key, 0):
            towns = set(seen.get("towns", ()))
            far = {z for cell, tiles in nearby.items() if tiles >= FAR_TILES for z in (rules_mod.zone(cell, maps),) if z in towns and z != here}
        same = mate is not None and fam is not None and games.family(mate.game) is fam
        zones = places | ({here} if here_ok else set())
        # (Balls: none before the first, nor while Captures interdites refuses them; in a Nuzlocke, the
        # game refuses them but in a zone whose first catch is to make: one there at least.)
        catch = 0 if not seen.get("balls") or self._event_on(room, "nocatch") else \
            sum(room.tracker.catchable(p.name, z, self._mate(room, p)) for z in zones) \
            if room.rules["mode"] in rules_mod.NUZLOCKE else math.inf
        details.update({"nopotion": "cochée à la fin de l'épisode si tu n'en as utilisé aucune",
                        "wildclean": "ses PV comparés avant et après le combat",
                        "trainerclean": "aucun Pokémon de ton équipe ne perd de PV", "dex": "celles de ton Pokédex"})
        return {"zones": zones, "places": places, "mons": len(fit), "box": box, "home": home,
                "has": set(p.has if p.has is not None else games.has(p.game)), "catch": catch,
                "fished": seen.get("fish") is not None and room.race.elapsed() - seen["fish"] <= SURF_RECENT * room.race.duration,
                "money": p.state.get("money", 0), "bike": bool(seen.get("bike")),
                "surf": seen.get("surf") is not None and room.race.elapsed() - seen["surf"] <= SURF_RECENT * room.race.duration,
                "trade": mate is not None and self._can_trade(room, p, mate), "meet": same,
                "status": any(m[4] & bingo.STATUSES for m in fit),
                "towns": len(_center_towns(maps) & (near | {here})), "far": far,
                "story_left": 100 - p.state.get("progress", 0),
                "six": sum(not m[5] for m in p.party) < 6 <= sum(not m[5] for m in p.party) + len(box),
                "badge": self._badge_due(room, p), "n": self._counts(room, p),
                "weak": [weak[6]] if weak else [], "strong": [strong[6]] if strong else [], "details": details}

    def _counts(self, room, p) -> dict:
        """A player's grid's counts, each kind's (bingo.counts): after their pace once PACE_MINUTES of
        their episodes are measured (Plays.pace), else for the room's episodes."""
        pace, minutes = room.plays.pace.get(p.name, {}), room.race.duration / 60
        known = pace.get("minutes", 0) >= PACE_MINUTES
        rate = lambda kind: pace.get(kind, 0) / pace["minutes"] if known and kind in bingo.PACED else 0
        scale = lambda n: self._scaled(room, n, 1)
        out = {kind: bingo.counts(kind, rate(kind), minutes, scale) for kind in [*bingo.DEFAULTS, "story"]}
        # (Never below half the room's usual: a pace near nothing would make it no objective at all.)
        return {kind: tuple(max(n, scale(bingo.DEFAULTS[kind][0]) // 2) for n in ns) if kind in bingo.DEFAULTS else ns
                for kind, ns in out.items()}

    def _badge_due(self, room, p) -> bool:
        """Whether a player's next badge is due in about an episode (BADGE_DUE) at their pace in this
        race: not when they are at its gym already (asked by the player), nor out of reach."""
        times = room.plays.badge_times.get(p.name, [])
        if len(times) < 2 or p.state.get("badges", 0) >= games.badges(p.game):
            return False
        due = (times[-1] - times[0]) / (len(times) - 1) - (room.race.elapsed() - times[-1])
        return BADGE_DUE[0] * room.race.duration <= due <= BADGE_DUE[1] * room.race.duration

    @staticmethod
    def _can_trade(room, p, mate) -> bool:
        """Whether two teammates may trade at the Wi-Fi Club (open from the duels' first badge): in a
        Soul-Link, a linked pair each has in their party (rules.py's trades); else two Pokemon each."""
        if not (duels.ready(p.state.get("badges")) and duels.ready(mate.state.get("badges"))):
            return False
        if room.rules["mode"] not in rules_mod.SOULLINK:
            return all(sum(1 for m in x.party if not m[5]) >= 2 for x in (p, mate))
        theirs = {m[6] for m in mate.party if len(m) >= 8 and not m[5]}
        return any((room.tracker.link(room.rules, p.name, m[6]) or (None, None))[1] in theirs for m in p.party if len(m) >= 8 and not m[5])

    def _bingo(self, room, name: str) -> dict | None:
        """A player's grid of the episode while it runs, not done yet."""
        mission = room.plays.missions.get(name)
        if mission is None or mission.get("kind") != "bingo" or mission["done"] or mission["episode"] != room.race.episode \
                or room.race.state != race_mod.RUNNING:
            return None
        return mission

    def _bingo_wild(self, room, p, zone: str, pid: int, fish: bool = False, balls: bool = False) -> None:
        """A wild battle (Hub.encounter, in every mode): its zone known to be come back to when on
        foot or by bike (not surfing: their Surf's Pokemon may be gone), a rod's (`fish`: when),
        Balls in the bag (`balls`), and into the player's grid."""
        seen = room.plays.wild.setdefault(p.name, {"zones": {}, "met": {}, "bike": False})
        if p.state.get("mode") != 2:
            seen["zones"][zone] = True
            seen["met"][pid] = zone
        seen["balls"] = balls
        if fish:
            seen["fish"] = room.race.elapsed()
        mission = self._bingo(room, p.name)
        if mission is not None:
            lead = next((m for m in p.party if len(m) >= 8 and not m[5] and m[2] > 0), None)
            bingo.wild(mission["got"], mission["start"], zone, lead, fish)
        tally = self._tally(room, p)
        if tally is not None:
            tally["wild"] = tally.get("wild", 0) + 1

    def bingo_battle(self, player, b: dict) -> None:
        """A battle over, as the player's game tells it (server.check_battle), into their grid and
        pace: a trainer beaten (with no HP lost, with no item used), a wild Pokemon beaten with the
        first of the party unhurt, the Balls thrown."""
        room = self.rooms.get(player.room)
        if room is None:
            return
        trainer, wild = b["won"] and b["trainer"], b["won"] and not b["trainer"]
        done = {"trainers": trainer, "trainerclean": trainer and not b["hurt"], "traineritem": trainer and not b["item"],
                "wildclean": wild and not b["lead"], "balls": b["balls"]}
        for c in self._counters(room, player):
            for key, n in done.items():
                c[key] = c.get(key, 0) + int(n)

    def bingo_potion(self, player) -> None:
        """A healing item used, as the player's game tells it: their grid's "nopotion" missed."""
        room = self.rooms.get(player.room)
        mission = self._bingo(room, player.name) if room is not None else None
        if mission is not None:
            mission["got"]["potion"] = 1

    def _tally(self, room, p) -> dict | None:
        """A player's counts for their pace (Plays.tally), this episode's while it runs."""
        if room.race.state != race_mod.RUNNING or room.race.episode < 1:
            return None
        tally = room.plays.tally.get(p.name)
        if tally is None or tally["episode"] != room.race.episode:
            self._fold_pace(room, every=False)  # (an episode ended with no one in the room: no end tick)
            tally = room.plays.tally[p.name] = {"episode": room.race.episode, "left": room.race.left(),
                                                "seen_lv": {m[6]: m[1] for m in p.party if len(m) >= 8 and not m[5]}}
        return tally

    def _counters(self, room, p) -> list:
        """Where a player's doings count: their grid's counts (while it runs, not done yet), and
        their pace's for the episode (while it runs)."""
        mission = self._bingo(room, p.name)
        return [c for c in (mission["got"] if mission else None, self._tally(room, p)) if c is not None]

    def _fold_pace(self, room, every: bool = True) -> None:
        """An episode over: its counts into each player's pace (bingo.PACED), for the counts of the
        grids to come (_counts); `every` False: only those of an episode before this one."""
        for name, tally in list(room.plays.tally.items()):
            if not every and tally["episode"] == room.race.episode:
                continue
            pace = room.plays.pace.setdefault(name, {"minutes": 0})
            pace["minutes"] += tally["left"] / 60
            for kind in bingo.PACED:
                n = tally.get(kind, 0)
                # (Never below 0: the relay's money taken before the game says it, an episode's end between.)
                pace[kind] = pace.get(kind, 0) + max(0, len(n) if isinstance(n, list) else n)
            del room.plays.tally[name]

    def _bingo_moved(self, room, p, before: dict) -> None:
        """A game's state (Hub.update), for the player's grid and pace: a bike ridden or the sea
        surfed, the money spent or won, the steps (by bike, surfing), the buildings and Pokemon
        Centers entered, the towns been to, the story's progress and the badges. `before`: the
        state's money, map, x, z, badges and progress before it."""
        st, maps = p.state, self._maps(room)
        seen = room.plays.wild.setdefault(p.name, {"zones": {}, "met": {}, "bike": False})
        seen["bike"] = seen["bike"] or st.get("mode") == 1
        if st.get("mode") == 2:  # (when: their Surf's Pokemon may be gone since, a Nuzlocke's)
            seen["surf"] = room.race.elapsed()
        zone = rules_mod.zone(st["map"], maps) if "map" in st else None
        if zone and st.get("mx") == 0 and TOWN.search(zone):
            seen.setdefault("towns", {})[zone] = True
        badges, was = st.get("badges"), before.get("badges")
        won = badges - was if None not in (badges, was) and badges > was else 0
        if won and room.race.state == race_mod.RUNNING:
            room.plays.badge_times.setdefault(p.name, []).extend([room.race.elapsed()] * won)
        counters = self._counters(room, p)
        add = lambda key, n: [c.__setitem__(key, c.get(key, 0) + n) for c in counters if n]
        if None not in (before.get("money"), st.get("money")):
            add("spend", max(0, before["money"] - st["money"]))
            add("earn", max(0, st["money"] - before["money"]))
        if before.get("map") == st.get("map") and None not in (before.get("x"), before.get("z")):
            step = max(abs(st["x"] - before["x"]), abs(st["z"] - before["z"]))
            step = step if step <= BIKE_JUMP else 0  # (a warp's jump: no step)
            add("walk", step)
            if room.race.state == race_mod.RUNNING:
                self._walk_eggs(room, p.name, step)
            add({1: "bike", 2: "surf"}.get(st.get("mode"), "walk"), step if st.get("mode") in (1, 2) else 0)
        if None not in (before.get("progress"), st.get("progress")):
            add("story", max(0, st["progress"] - before["progress"]))
        if None not in (before.get("dex"), st.get("dex")):
            add("dex", max(0, st["dex"] - before["dex"]))
        for c in counters:
            if zone and st.get("mx", 0) != 0 and rules_mod.inside(st["map"], maps) and st["map"] not in c.setdefault("rooms", []):
                c["rooms"].append(st["map"])
            center = zone.split(" Pokémon Center")[0] if zone and " Pokémon Center" in zone else None
            if center and center not in c.setdefault("centers", []):
                c["centers"].append(center)
        mission = self._bingo(room, p.name)
        if mission is None:
            return
        got = mission["got"]
        if zone and zone not in got.setdefault("towns", []):
            got["towns"].append(zone)
        if won:
            got["badge"] = got.get("badge", 0) + won
            got["badgeclean"] = got.get("badgeclean", 0) + (won if not got.get("ko") else 0)
            got["badgesmall"] = got.get("badgesmall", 0) + (won if sum(not m[5] for m in p.party) <= bingo.SMALL_TEAM else 0)

    def _bingo_again(self, room, p) -> None:
        """A player's new run (camps.py: a blank save), its first party here: their grid of the
        episode kept with its counts (asked by the player, 21 November 2026), but its cells about the
        old run (LOCAL: its Pokemon, the zones it had been to) changed for cells the new run can do,
        in their teammate's grid too (one grid for both), and who is who in it made the new run's."""
        mission = self._bingo(room, p.name)
        mission.pop("again")
        mate = self._bingo_mate(room, p)
        theirs = room.plays.missions.get(mission["start"]["mate"]) if mission["start"]["mate"] else None
        shared = theirs is not None and theirs["episode"] == mission["episode"] and theirs["cells"] == mission["cells"]
        team = [p] + ([mate] if mate else [])
        facts = [self._bingo_facts(room, x, team) for x in team]
        mine = facts[0]
        mission["start"].update(weak=mine["weak"], strong=mine["strong"], box=mine["box"], home=mine["home"],
                                details=mine["details"], **({"theirs": [m[6] for m in mate.party if len(m) >= 8]} if mate else {}))
        if shared and mate:
            theirs["start"]["theirs"] = [m[6] for m in p.party if len(m) >= 8]
        key = lambda c: (c["kind"], c.get("zone"), c["n"])
        cells = list(mission["cells"])
        spare = [c for c in bingo.options(facts) if c["kind"] not in LOCAL and key(c) not in {key(x) for x in cells}
                 and bingo.progress(c, mission["got"]) < c["n"]]  # (none done already: a line not made by itself)
        changed = 0
        for i, cell in enumerate(cells):
            if cell["kind"] not in LOCAL or not spare:  # shortcut: kept when nothing is left to give, a grid too small for that is rare
                continue
            alike = [c for c in spare if bingo.THEMES[c["kind"]] == bingo.THEMES[cell["kind"]]] or spare
            cells[i] = alike[self.rng.randrange(len(alike))]
            spare = [c for c in spare if key(c) != key(cells[i])]
            changed += 1
        mission["cells"] = cells
        if shared:
            theirs["cells"] = cells
        if changed:
            room.note(p.name, "🔄 Bingo de %s : sa grille continue sur sa nouvelle partie, %d case(s) de l'ancienne changée(s)"
                      % (p.name, changed), "rule")

    def _bingo_party(self, room, p) -> None:
        """A game's party (Hub.set_party), for the player's grid and pace: the levels gained, a K.O.
        (one of the party falling), six Pokemon in it."""
        mons = [m for m in p.party if len(m) >= 8 and not m[5]]
        if mons and (self._bingo(room, p.name) or {}).get("again"):
            self._bingo_again(room, p)
        for c in self._counters(room, p):
            seen, gained = c.setdefault("seen_lv", {}), c.setdefault("lv", {})
            for m in mons:
                was = seen.get(m[6])
                if was is not None and m[1] > was:
                    gained[m[6]] = gained.get(m[6], 0) + m[1] - was
                    c["levels"] = c.get("levels", 0) + m[1] - was
                seen[m[6]] = max(m[1], was or 0)
        mission = self._bingo(room, p.name)
        if mission is None:
            return
        got = mission["got"]
        got["weaklv"] = sum(got["lv"].get(pid, 0) for pid in mission["start"]["weak"])
        up = got.get("up")
        if up is not None and any(m[6] in up and m[2] == 0 for m in mons):
            got["ko"] = 1
        got["up"] = [m[6] for m in mons if m[2] > 0]
        if len(mons) >= 6:
            got["six"] = 1

    def _bingo_together(self, room, mission: dict, p, mate, step: float) -> None:
        """Each tick, a 2v2 grid's "meet" (the teammates in one zone) and "near" (NEAR tiles apart
        or less, NEAR_SECONDS on end: _near)."""
        got, maps = mission["got"], self._maps(room)
        same = "map" in p.state and "map" in mate.state and rules_mod.zone(p.state["map"], maps) == rules_mod.zone(mate.state["map"], maps)
        # (Both only once they have been in two zones: a duo starting in one town has no free cell.)
        got["apart"] = got.get("apart", False) or not same
        if same and got["apart"]:
            got["meet"] = 1
        close = got["apart"] and self._near(p.state, mate.state)
        got["near_s"] = got.get("near_s", 0) + step if close else 0
        if got["near_s"] >= bingo.NEAR_SECONDS:
            got["near"] = 1

    @staticmethod
    def _near(a: dict, b: dict) -> bool:
        """Whether two players' states are NEAR tiles apart or less: both on the outdoors' grid (matrix
        0), or both on one map of another grid (Black 2's Castelia City, a bridge, Join Avenue or a
        house each has its own: the race of 21 November 2026 never ticked "near" there)."""
        if not all(k in s for s in (a, b) for k in ("mx", "map", "x", "z")) or a["mx"] != b["mx"]:
            return False
        if a["mx"] != 0 and a["map"] != b["map"]:  # (another grid: one building's, its coordinates its own)
            return False
        return max(abs(a["x"] - b["x"]), abs(a["z"] - b["z"])) <= bingo.NEAR

    def _bingo_done(self, room, mission: dict, names: dict) -> bool:
        """Whether a grid has a line done, by each teammate in a 2v2 (any line each, bingo.line)."""
        team = {name: m for name, m in room.plays.missions.items() if m is mission}
        mate = mission["start"]["mate"]
        if mate is not None:
            theirs = room.plays.missions.get(mate)
            if theirs is None or theirs["episode"] != mission["episode"] or theirs["cells"] != mission["cells"]:
                return False
            team[mate] = theirs
        for name, m in team.items():  # (a trade: a Pokemon of the teammate's party at the start, now in theirs)
            if name in names and any(len(x) >= 8 and x[6] in m["start"]["theirs"] for x in names[name].party):
                m["got"]["trade"] = 1
        return bingo.line(*(bingo.ticked(m["cells"], m["got"]) for m in team.values()))

    @staticmethod
    def _scaled(room, n: float, least: int = 2) -> int:
        """`n` for an episode of race.DEFAULT_MINUTES, made to this room's episodes' length."""
        return max(least, int(n * room.race.duration / (race_mod.DEFAULT_MINUTES * 60) + 0.5))

    def _reached(self, room, p) -> tuple | None:
        """The matrix's squares a player can get to in the episode's time, and the steps (None: not known)."""
        if not room.matrix or not p.outdoor:
            return None
        try:
            spots, steps, _ = self._reach(room, [p])
        except (RaceError, ValueError):
            return None
        w = room.matrix["w"]
        return {z // 32 * w + x // 32 for x, z in (spots[0] if spots else [])}, steps

    def _distances(self, room, p, reach) -> dict:
        """The towns and routes within a player's reach, but their map: each one's nearest square from
        them, in tiles (from the middle of each square)."""
        if reach is None:
            return {}
        w, cells, here, nearest = room.matrix["w"], room.matrix["cells"], p.state.get("map"), {}
        for i in reach[0]:
            apart = max(abs(i % w * 32 + 16 - p.outdoor[0]), abs(i // w * 32 + 16 - p.outdoor[1]))
            cell = cells[i] if 0 <= i < len(cells) else None
            if cell is not None and cell != here and self._place_name(room, cell):
                nearest[cell] = min(apart, nearest.get(cell, apart))
        return nearest

    def _place_name(self, room, header: int) -> str:
        """A town's or a route's name, in French, from its pair's maps' table ("" without one)."""
        maps = self._maps(room)
        if not maps:
            return ""
        name = rules_mod.zone_name(rules_mod.zone(header, maps))
        return "" if name.startswith("carte ") else name

    @staticmethod
    def can_give_legend(player) -> bool:
        """Whether a player's game can give them a Pokemon (its caps' "givemon")."""
        return "givemon" in (player.caps or ())

    def _offer_legend(self, room, player, why: str) -> list | None:
        """The choice of a legend on the player's page (the mutator's legend_choices, drawn from their
        game's Pokedex), at their best Pokemon's level; `why` for the log. None for a game that cannot
        give one (can_give_legend)."""
        top = games.top_species(player.game, player.species)
        pool = sorted(s for s in games.LEGENDARIES if s <= top)
        count = room.rules.get("legend_choices", LEGEND_CHOICES)
        if not self.can_give_legend(player) or len(pool) < count:
            return None
        level = max([m[1] for m in player.party if not m[5]], default=5)
        options = self.rng.sample(pool, count)
        room.plays.legends[player.name] = {"options": options, "level": max(1, min(100, level))}
        room.note(player.name, "🌟 %s : un légendaire à choisir pour %s (%s)" % (why, player.name, ", ".join(rules_mod.species_name(s) for s in options)),
                  "wheel")
        return self._effects(player, {"kind": "note", "hud": "BONUS : CHOISIS TON LEGENDAIRE", "hint": "SUR TA PAGE JOUEUR"})

    def _take_legend(self, room, player, body: dict) -> list:
        """The legend the player chose of their streak's three, in a legendary egg (eggs.py): given
        to their game when its steps are walked, at their best Pokemon's level then, and known to the
        rules (rules.Tracker.gifts: no catch, the Soul-Link's own link)."""
        offer = room.plays.legends.get(player.name)
        pick = body.get("pick")
        if offer is None:
            raise RaceError("no legend for you")
        if isinstance(pick, bool) or not isinstance(pick, int) or not 0 <= pick < len(offer["options"]):
            raise RaceError("choose one of the legends")
        del room.plays.legends[player.name]
        species = offer["options"][pick]
        room.note(player.name, "🌟 %s choisit %s" % (player.name, rules_mod.species_name(species)), "wheel")
        return self._legend_egg(room, player, species)

    @staticmethod
    def can_give_stone(player) -> bool:
        """Whether a player's game has the Mega Stones: a Black 2 hack's (its caps' "species")."""
        return (player.species or 0) > games.FAMILIES["IRE"].species

    def _stone_options(self, room, player) -> list:
        alive = [m[0] for m in player.party if not m[5] and m[2] > 0]
        return megas.options(alive, set(room.plays.stones_given.get(player.name, [])), self.rng)

    def _offer_stone(self, room, player, before: dict) -> list:
        """The badges' gift (Hub.update: those won since `before`, while an episode runs): a Mega
        Stone each, chosen of three on the player's page, for their party's Pokemon alive that can
        Mega Evolve first (megas.options)."""
        badges, was = player.state.get("badges"), before.get("badges")
        if None in (badges, was) or badges <= was or room.race.state != race_mod.RUNNING or not self.can_give_stone(player):
            return []
        won, offer = badges - was, room.plays.stones.get(player.name)
        if offer:
            offer["left"] += won
            return []
        options = self._stone_options(room, player)
        if not options:
            return []
        room.plays.stones[player.name] = {"options": options, "left": won}
        room.note(player.name, "💎 Badge : une Méga-Gemme à choisir pour %s (%s)" % (player.name, ", ".join(megas.NAMES[i] for i in options)),
                  "wheel")
        return self._effects(player, {"kind": "note", "hud": "BADGE : CHOISIS TA MEGA-GEMME", "hint": "SUR TA PAGE JOUEUR"})

    def _take_stone(self, room, player, body: dict) -> list:
        """The Mega Stone the player chose of their badge's three, in their Bag."""
        offer = room.plays.stones.get(player.name)
        pick = body.get("pick")
        if offer is None:
            raise RaceError("no Mega Stone for you")
        if isinstance(pick, bool) or not isinstance(pick, int) or not 0 <= pick < len(offer["options"]):
            raise RaceError("choose one of the Mega Stones")
        item = offer["options"][pick]
        room.plays.stones_given.setdefault(player.name, []).append(item)
        offer["left"] -= 1
        offer["options"] = self._stone_options(room, player) if offer["left"] > 0 else []
        if not offer["options"]:
            del room.plays.stones[player.name]
        name = megas.NAMES[item]
        room.note(player.name, "💎 %s choisit la %s" % (player.name, name), "wheel")
        return self._effects(player, {"kind": "item", "item": item, "count": 1, "bonus": True, "kept": True, "label": name,
                                      "hud": overlay("BONUS " + name)[:40], "hint": "DANS TON SAC : POCHE OBJETS",
                                      "src": "MEGA-GEMME DU BADGE (PAGE JOUEUR)"})

    def _streak_prize(self, room, player, index: int, streak: int) -> dict:
        """A mission's prize, better as its player's streak grows: its tier raised (STREAK_TIERS), then
        doubled (STREAK_DOUBLED); in a Nuzlocke, one revive at most still."""
        base = fx.tier(player.state.get("badges"), games.badges(player.game))
        up = STREAK_TIERS[min(streak, len(STREAK_TIERS) - 1)]
        bonus, _, make = fx.SLOTS[index]
        effect = {**make(min(fx.TIERS - 1, base + up)), "bonus": bonus}
        if streak >= STREAK_DOUBLED:
            effect = fx.doubled(effect)
        if streak > 1:
            effect = {**effect, "hint": "SERIE DE %d MISSIONS" % streak}
        return self._capped(room, effect)

    def _mission_money(self, room, player, amount: int) -> None:
        """Money the relay takes from a player or gives them (the wheel, a duel, a bet, an auction):
        not spent nor won for their grid and pace (the game's money moves for it as for a purchase)."""
        for c in self._counters(room, player):
            key = "spend" if amount < 0 else "earn"
            c[key] = c.get(key, 0) - abs(amount)

    # --- each tick

    @staticmethod
    def _hold_plays(plays: Plays, seconds: float) -> None:
        """The strategy's times on the hub's clock pushed back `seconds`, the time their room was
        empty (a restart, everyone gone): the chests, the revenge, the auction and the potato's
        last pass wait for the players' return. (Not the auction: it counts the race's time, which
        a restart pauses.)"""
        plays.chests = {name: until + seconds for name, until in plays.chests.items()}
        for timed, key in ((plays.revenge, "until"), (plays.potato, "passed")):
            if timed is not None:
                timed[key] += seconds

    def _tick_plays(self, room, step: float, now: float, ended: bool) -> list:
        """The strategy's clocks: the potato, the chests, the revenge, the auction, the missions, the
        bets' next badge, the bounties and spies that run out."""
        plays, out = room.plays, []
        names = {p.name: p for p in room.players.values()}
        running = room.race.state == race_mod.RUNNING
        if plays.potato is not None:
            if plays.potato["holder"] not in names:
                plays.potato = None if not names else {**plays.potato, "holder": self.rng.choice(sorted(names))}
            elif running:
                plays.potato["left"] -= step
                if plays.potato["left"] <= 0:
                    holder, gave = names[plays.potato["holder"]], plays.potato.get("from")
                    plays.potato = None
                    # (Never a potato again: it would start over on the same page.)
                    slot = self._drawn(room, holder, bonus=False, but=NOT_DRAWN | {"potato"})
                    room.note(holder.name, "💥 La patate chaude explose sur %s" % holder.name, "wheel")
                    if slot is not None:
                        out += self._effects(holder, {**fx.doubled(self._prize(slot, holder)), "by": "LA PATATE", "cause": gave,
                                                      "src": overlay("PATATE CHAUDE" + (" DE " + gave if gave else ""))})
        for name, until in list(plays.chests.items()):
            if until <= now and name in names:
                out += self._open_chest(room, names[name], {}, pick=self.rng.randrange(3))
        if plays.revenge is not None and plays.revenge["until"] <= now:
            by = names.get(plays.revenge["by"])
            out += self._take_revenge(room, by, {}, pick=self.rng.randrange(len(plays.revenge["options"]))) if by else []
            plays.revenge = None
        if plays.auction is not None and "on" not in plays.auction:
            # (Saved before 25 November 2026, its end on the hub's clock: what it had left, in race time.)
            left = min(max(0.0, plays.auction["until"] - now), AUCTION_SECONDS)
            plays.auction = {**plays.auction, "until": room.race.elapsed() + left, "on": running}
        if plays.auction is not None and running and not plays.auction.get("on", True):
            plays.auction["on"] = True  # (opened in a pause: the next episode starts it)
            out += self._auction_news(room, "ENCHERE OUVERTE : 3 MIN", "LOT : " + overlay(plays.auction["prize"]["label"]))
        if plays.auction is not None and plays.auction.get("on", True) and plays.auction["until"] <= room.race.elapsed():
            auction, plays.auction = plays.auction, None
            bids = {n: m for n, m in auction["bids"].items() if n in names}
            winner = max(bids, key=bids.get) if bids else auction["by"] if auction["by"] in names else None
            if winner is not None:
                price = bids.get(winner, 0)
                room.note(winner, "🔨 %s remporte « %s »%s" % (winner, auction["prize"]["label"], " pour %d P$" % price if price else ""), "wheel", everyone=True)
                out += (self._pay(names[winner], -price, "ENCHERE : -%d ARGENT" % price) if price else []) + \
                    self._effects(names[winner], {**auction["prize"], "src": "ENCHERE GAGNEE"})
        if ended and room.rules["revenge"]:
            out += self._start_revenge(room)
        if running:
            self._assign_missions(room)
            for p in names.values():  # (each one's pace from the episode's start: the party's levels then)
                self._tally(room, p)
            for name, mission in plays.missions.items():
                mate = names.get(mission.get("start", {}).get("mate"))
                if name in names and mate is not None and self._bingo(room, name) is mission:
                    self._bingo_together(room, mission, names[name], mate, step)
        if ended:  # (the grids' last look, with what only an episode's end says: "noko")
            for mission in plays.missions.values():
                if mission.get("kind") == "bingo" and mission["episode"] == room.race.episode:
                    mission["got"]["end"] = True
            self._fold_pace(room)
        for name, mission in plays.missions.items():
            live = self._bingo(room, name) is mission or (ended and mission.get("kind") == "bingo" and not mission["done"]
                                                          and mission["episode"] == room.race.episode)
            if name in names and live and self._bingo_done(room, mission, names):
                mission["done"] = True
                streak = plays.streaks[name] = plays.streaks.get(name, 0) + 1
                legend_at = room.rules.get("legend_streak", STREAK_LEGEND)
                if legend_at and streak >= legend_at:
                    plays.streaks.pop(name, None)  # (the streak's end: it starts again)
                    room.note(name, "🎯 Mission réussie pour %s : une ligne de son bingo (série de %d)" % (name, streak), "wheel")
                    offer = self._offer_legend(room, names[name], "Série de %d missions" % streak)
                    if offer is not None:
                        out += offer
                        continue
                    room.note(name, "🌟 Le légendaire n'est pas encore dans le jeu de %s : un gros bonus à la place" % name, "wheel")
                slot = self._drawn(room, names[name], bonus=True, base=self.mission_odds)  # (the organiser's for missions)
                effect = self._streak_prize(room, names[name], slot, streak) if slot is not None else None
                room.note(name, "🎯 Mission réussie pour %s : une ligne de son bingo%s%s" % (name, " → " + effect["label"] if effect else "",
                          " (série de %d)" % streak if streak > 1 else ""), "wheel")
                out += self._effects(names[name], {**effect, "src": "MISSION REUSSIE (BINGO)"}) if effect else []
        for name, p in names.items():
            badges, seen = p.state.get("badges"), plays.badges.get(name)
            if badges is None:
                continue
            plays.badges[name] = badges
            if seen is not None and badges > seen and plays.bets:
                out += self._settle_bets(room, name, names)
        for by, bounty in list(plays.bounties.items()):
            if bounty["episode"] != room.race.episode or (ended and room.race.state == race_mod.OVER):
                del plays.bounties[by]
                room.note(by, "💰 La prime de %s sur %s n'est pas touchée : perdue" % (by, bounty["target"]), "wheel")
        for name, spy in list(plays.spies.items()):
            if spy["until"] <= room.race.elapsed():
                del plays.spies[name]
        return out

    def _settle_bets(self, room, winner: str, names: dict) -> list:
        """The next badge won by `winner`: the pot to those who bet on them, by their stakes."""
        bets, room.plays.bets = room.plays.bets, {}
        pot = sum(b["amount"] for b in bets.values())
        right = {n: b["amount"] for n, b in bets.items() if b["on"] == winner}
        if not right:
            room.note(winner, "🎲 %s a le badge : personne n'avait parié sur lui, la cagnotte de %d P$ est perdue" % (winner, pot), "wheel")
            return []
        out = []
        for name, amount in right.items():
            share = round(pot * amount / sum(right.values()))
            room.note(name, "🎲 %s a le badge : %s gagne %d P$" % (winner, name, share), "wheel")
            if name in names:
                out += self._pay(names[name], share, "PARI GAGNE +%d ARGENT" % share)
        return out

    # --- for the pages

    def _plays_public(self, room) -> dict:
        """The strategy as the pages show it (the chests' contents are drawn as they open)."""
        plays, now, elapsed = room.plays, self.clock(), room.race.elapsed()
        by_name = {p.name: p for p in room.players.values()}
        turning = [p for p in self.pending if p.room == room.code]
        return {
            "inventory": {n: [{"id": it["id"], "kind": it["kind"], "label": it["label"]} for it in items] for n, items in plays.inventory.items()},
            "potato": {"holder": plays.potato["holder"], "left": max(0, round(plays.potato["left"]))} if plays.potato else None,
            "chests": {n: max(0, round(u - now)) for n, u in plays.chests.items()},
            "revenge": {"by": plays.revenge["by"], "target": plays.revenge["target"], "left": max(0, round(plays.revenge["until"] - now)),
                        "why": plays.revenge.get("why", "revenge"),
                        "options": [(self._prize(i, by_name[plays.revenge["target"]]) if plays.revenge["target"] in by_name
                                     else fx.effect(i, None))["label"] for i in plays.revenge["options"]]}
                       if plays.revenge else None,
            "auction": {"by": plays.auction["by"], "prize": plays.auction["prize"]["label"], "left": max(0, round(plays.auction["until"] - elapsed)),
                        "on": plays.auction.get("on", True) and room.race.state == race_mod.RUNNING,
                        "top": max(plays.auction["bids"].values(), default=0),
                        "leader": max(plays.auction["bids"], key=plays.auction["bids"].get) if plays.auction["bids"] else None}
                       if plays.auction else None,
            "missions": {n: self._mission_view(room, n, m) for n, m in plays.missions.items() if m["episode"] == room.race.episode},
            "legends": {n: {"options": [{"species": s, "name": rules_mod.species_name(s)} for s in o["options"]], "level": o["level"]}
                        for n, o in plays.legends.items()},
            "stones": {n: [{"item": i, "name": megas.NAMES[i]} for i in o["options"]] for n, o in plays.stones.items()},
            "eggs": self.eggs_public(room),
            "bets": {n: dict(b) for n, b in plays.bets.items()},
            "bounties": {n: {"target": b["target"], "amount": b["amount"]} for n, b in plays.bounties.items()},
            "bets_open": self._bets_open(room),  # (three sides at least: the player page's bet and bounty)
            "spies": {n: {"target": s["target"], "left": round(s["until"] - elapsed)} for n, s in plays.spies.items() if s["until"] > elapsed},
            # (A Deuxième chance's zone, and what it would undo there, for its holder's page.)
            "second": {n: self._second_view(room, by_name[n]) for n, items in plays.inventory.items()
                       if n in by_name and any(it["kind"] == "second" for it in items)},
            # (A TM machine's choice: its holder's game's TMs, the strongest first.)
            "tms": {n: tms_mod.options(by_name[n].tms) for n, items in plays.inventory.items()
                    if n in by_name and by_name[n].tms and any(it["kind"] == "tm" for it in items)},
            # (Whose wheel turns: a swap's; whose will stop on a malus: a Joker's.)
            "turning": [p.player for p in turning],
            "malus": [p.player for p in turning if p.effects and p.effects[0].get("bonus") is False],
        }

    @staticmethod
    def _mission_view(room, name: str, m: dict) -> dict:
        """A player's grid for their page: each cell's words and how far they are ("have"), and in a
        2v2 how far their teammate is on it ("mate"; None, and the view's "mate" None: alone)."""
        view = {"text": m["text"], "done": m["done"], "streak": room.plays.streaks.get(name, 0)}
        if m.get("kind") != "bingo":
            return view
        start = m["start"]
        theirs = room.plays.missions.get(start["mate"]) if start["mate"] else None
        mate = theirs["got"] if theirs and theirs["episode"] == m["episode"] and theirs["cells"] == m["cells"] else None
        soullink = room.rules["mode"] in rules_mod.SOULLINK
        view["mate"] = start["mate"] if mate else None
        view["cells"] = [{"text": bingo.text(c, rules_mod.zone_name(c["zone"]) if "zone" in c else "", start["mate"] or "", soullink),
                          "detail": start["details"].get(c["kind"], ""), "have": min(bingo.progress(c, m["got"]), c["n"]), "n": c["n"],
                          "mate": min(bingo.progress(c, mate), c["n"]) if mate else None}
                         for c in m["cells"]]
        return view
