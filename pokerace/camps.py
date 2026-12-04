"""PokeRace: a camp's GAME OVER and its new start. A camp is a 2v2 team, or a player alone.

In a Nuzlocke, a camp whose Pokemon are all dead (none able to fight, no revive of the wheel's
waiting in a bag) has lost: its games are told {"t": "gameover", "on": 1}, which freezes them
under a banner (frontend/multiplayer.h, DrawRace), and its players start again on another ROM.
A game that comes back is told after its first state, once its save is known: a blank one is
the player's new start, and nothing to freeze.

room.over: player name -> True, told GAME OVER; False, lifted by the organiser while the camp is
still lost (its dead stay dead, and it is not told again till a Pokemon of it lives again).

A blank save (the play time back to a few minutes, no badge; the rules' "new_save", on by
default) starts its player's run again: their Pokemon, zones and the rest forgotten, and those
of a teammate still frozen on the lost run with them (the old run's links go). The organiser
can start a camp again by hand (reset), or lift its GAME OVER (lift).

Hub (server.py) takes these as a mixin: they use its rooms and its Player and Room fields."""
from __future__ import annotations

import playtime
import rules as rules_mod
from race import RaceError

NEW_SAVE_SECS = 600  # a blank save's play time at most when the relay first hears it


def game_over(on: bool) -> dict:
    return {"t": "gameover", "on": 1 if on else 0}


def blank_save(before: int | None, state: dict) -> bool:
    """Whether a game's state is a new save's, after the play time `before` (None: not known)."""
    play = state.get("playtime")
    return (before is not None and play is not None and play <= NEW_SAVE_SECS
            and before - play >= playtime.BACK and not state.get("badges"))


def camp(rules: dict, name: str) -> list:
    """A player's camp: their 2v2 team, or themselves alone."""
    if rules["format"] == "2v2":
        team = next((t for t in rules["teams"].values() if name in t), None)
        if team:
            return list(team)
    return [name]


def lost(rules: dict, tracker: rules_mod.Tracker, names: list) -> bool:
    """A Nuzlocke camp with Pokemon, all of them dead or out, and no revive waiting in a bag."""
    if rules["mode"] not in rules_mod.NUZLOCKE or any(tracker.given.get(n, 0) > 0 for n in names):
        return False
    mons = [tracker.mons.get(n) for n in names]
    if not all(mons):  # (one with none yet: starting again)
        return False
    return all(m.dead or m.void for ms in mons for m in ms.values())


class Camps:
    def _tell(self, room, names, on: bool) -> list:
        """The GAME OVER, or its end, to the games of `names` here."""
        out = []
        for p in room.players.values():
            if p.name in names:
                p.over_told = on
                out.append((p.id, game_over(on)))
        return out

    def _camp_check(self, room, name: str) -> list:
        """After a party (Hub.set_party): the player's camp told GAME OVER when it has lost."""
        names = camp(room.rules, name)
        if not lost(room.rules, room.tracker, names):
            for n in names:  # (alive again: a lifted GAME OVER may come again)
                if room.over.get(n) is False:
                    del room.over[n]
            return []
        new = [n for n in names if n not in room.over]
        if not new:
            return []
        room.over.update({n: True for n in new})
        room.note(name, "💀 GAME OVER pour %s : plus aucun Pokémon en état de se battre. Changez de ROM et recommencez."
                  % " et ".join(names), "rule")
        return self._tell(room, new, True)

    def _camp_seen(self, room, player, state: dict) -> list:
        """A game's state, before its play time is counted (Hub.update): a blank save starts its
        player again; a lost game is told GAME OVER once its save is known."""
        out = []
        seen = room.watch.players.get(player.name)
        if "playtime" in state and room.rules.get("new_save", True) and blank_save(seen and seen.last, player.state):
            out += self._start_again(room, player.name)
        if room.over.get(player.name) and not player.over_told:
            out += self._tell(room, [player.name], True)
        return out

    def _start_again(self, room, name: str) -> list:
        """A player's blank save: their run forgotten, and their teammates' still on the lost one."""
        mates = [n for n in camp(room.rules, name) if n != name and n in room.over]
        if name not in room.tracker.mons and name not in room.over and not mates:
            return []
        self._forget(room, [name] + mates)
        room.watch.players.pop(name, None)  # (its play time starts again: no save loaded again)
        out = self._tell(room, [name], False) if room.over.pop(name, None) is not None else []
        room.note(name, "🔄 %s commence une nouvelle partie : son Nuzlocke repart de zéro%s."
                  % (name, " (avec %s)" % " et ".join(mates) if mates else ""), "rule")
        return out

    def _forget(self, room, names: list) -> None:
        """What the relay knows of these players' runs: their Pokemon and all that goes with them."""
        for n in names:
            room.tracker.forget(n)
            room.league.pop(n, None)
            room.marks.pop(n, None)
            room.plays.wild.pop(n, None)  # (the old run's zones and Balls: a grid's facts)
            mission = room.plays.missions.get(n)
            if mission is not None and mission.get("kind") == "bingo" and not mission["done"]:
                mission["again"] = True  # (kept, its old run's cells changed: Strategy._bingo_again)
            for p in room.players.values():
                if p.name == n:
                    p.revive_times, p.redo_at = [], 0.0
        room.unpaired = {k: v for k, v in room.unpaired.items() if not {k[0], k[2]} & set(names)}
        room.unpaired_told = {k: v for k, v in room.unpaired_told.items() if not {k[0], k[2]} & set(names)}

    def _camp_named(self, room, key) -> list:
        """The camp the organiser names: a 2v2 team ("A", "B"), or a player and theirs."""
        key = key.strip().upper() if isinstance(key, str) else ""
        if room.rules["format"] == "2v2" and room.rules["teams"].get(key):
            return list(room.rules["teams"][key])
        known = ({p.name for p in room.players.values()} | set(room.tracker.mons) | set(room.over)
                 | {n for t in room.rules["teams"].values() for n in t})
        if key not in known:
            raise RaceError("no such camp")
        return camp(room.rules, key)

    def camp_action(self, room_code, key, action) -> tuple[dict, list]:
        """The organiser's "lift" (the GAME OVER off, the dead still dead) or "reset" (the camp's run
        forgotten, as a new one) for a camp. Returns its players and what to send."""
        room = self.rooms.get(room_code.upper()) if isinstance(room_code, str) else None
        if room is None:
            raise RaceError("no such room")
        if action not in ("lift", "reset"):
            raise RaceError("a camp is lifted or reset")
        names = self._camp_named(room, key)
        frozen = [n for n in names if room.over.get(n)]
        if action == "lift":
            if not frozen:
                raise RaceError("this camp is not in GAME OVER")
            room.over.update({n: False for n in frozen})
            room.note(names[0], "▶️ GAME OVER levé par l'organisateur pour %s (les morts restent morts)." % " et ".join(names), "rule")
        else:
            self._forget(room, names)
            for n in names:
                room.over.pop(n, None)
                room.watch.players.pop(n, None)
            room.note(names[0], "🔄 L'organisateur remet %s à zéro : nouvelle partie." % " et ".join(names), "rule")
        return {"players": names, "over": {n: room.over.get(n) for n in names}}, self._tell(room, frozen, False)
