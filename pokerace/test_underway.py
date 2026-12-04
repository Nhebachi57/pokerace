"""Tests for what is under way in each game's corner, and for a game that comes back: python -m unittest discover pokerace"""
import random
import unittest

import bingo
import server as relay
import underway
from test_effects import Clock
from test_episodes import ALL_CAPS, CALM, only


class UnderwayTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3))
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.b, _ = self.hub.join("RACE1", "OLGA", "CPUE")
        self.a.caps, self.b.caps = ALL_CAPS | {"now"}, set(ALL_CAPS)  # (OLGA's game: one of before)
        self.room = self.hub.rooms["RACE1"]
        self.hub.set_rules("RACE1", {**CALM, "missions": False, "revenge": False})  # (none but these tests')
        self.hub.race_action("RACE1", "start")

    def now_of(self, out, player):
        return [m["rows"] for pid, m in out if pid == player.id and m["t"] == "now"]

    def test_the_rows_go_when_they_change_to_the_games_that_draw_them(self):
        self.assertEqual(self.now_of(self.hub.tick(), self.a), [""])  # (nothing under way: said once)
        self.room.shields.add("SACHA")
        self.room.vision["SACHA"] = {"blind": self.room.race.elapsed() + 60}
        out = self.hub.tick()
        self.assertEqual(self.now_of(out, self.a), ["b:BOUCLIER : PROCHAIN MALUS BLOQUE|m:COEQUIPIER INVISIBLE (EPISODE)"])
        self.assertEqual([m for pid, m in out if pid == self.b.id and m["t"] == "now"], [])
        self.assertEqual(self.now_of(self.hub.tick(), self.a), [])  # (the same: not again)

    def test_the_page_choices_the_mission_and_the_reserve(self):
        plays = self.room.plays
        plays.potato = {"holder": "SACHA", "left": 60, "passed": 0.0}
        cells = [{"kind": "spend", "n": 100}] + [{"kind": "wild", "n": n} for n in range(1, 16)]
        plays.missions["SACHA"] = {"kind": "bingo", "text": "Fais une ligne...", "episode": self.room.race.episode, "cells": cells,
                                   "start": {"mate": None, "details": {}}, "got": {**bingo.fresh(), "wild": 2}, "done": False}
        plays.bounties["OLGA"] = {"target": "SACHA", "amount": 500, "episode": 1}
        plays.inventory["SACHA"] = [{"id": 1, "kind": "speed", "label": "Turbo", "effect": {"hud": "BONUS TURBO X2 2 MIN"}}]
        self.room.duels.append(relay.duels.Duel(1, "OLGA", against="SACHA"))
        self.assertEqual(underway.rows(self.room, "SACHA"), [
            "i:DUEL CONTRE OLGA", "m:PATATE CHAUDE : PASSE-LA SUR TA PAGE", "i:BINGO : 2/16 CASES - UNE LIGNE A FAIRE",
            "m:PRIME SUR TOI : 500 ARGENT", "b:EN RESERVE : TURBO X2 2 MIN"])
        self.assertEqual(underway.rows(self.room, "OLGA"), ["i:DUEL CONTRE SACHA", "i:TA PRIME SUR SACHA : 500 ARGENT"])

    def test_the_episodes_events_the_games_do_not_count_down(self):
        self.hub.set_rules("RACE1", only("cursed", missions=False, revenge=False))
        self.clock.now += self.room.race.left()
        self.hub.tick()
        self.hub.race_action("RACE1", "start")
        self.assertEqual(underway.rows(self.room, "SACHA"), ["m:EVENEMENT : ROUE MAUDITE"])

    def test_words_in_the_games_font(self):
        self.assertEqual(underway.text("Épidémie | l'été : 300 P$"), "EPIDEMIE L ETE : 300 ARGENT")
        self.assertLessEqual(len(underway.text("A" * 200)), underway.MAX_ROW)

    # A game that comes back.

    def come_back(self, player):
        """The player's game gone, then joining again (a new connection: a new player for the relay)."""
        self.hub.leave(player)
        self.clock.now += 1
        back, out = self.hub.join("RACE1", player.name, player.game)
        back.caps = ALL_CAPS | {"now"}
        return back, out

    def test_a_game_that_comes_back_gets_its_timed_effects_for_the_time_left(self):
        self.hub._effects(self.a, {"kind": "freeze", "secs": 30, "bonus": False, "label": "Gel", "hud": "MALUS : GEL"})
        self.hub._effects(self.a, {"kind": "money", "amount": 100, "hud": "BONUS +100"})  # (not timed)
        self.clock.now += 10
        back, out = self.come_back(self.a)
        effects = [(m["kind"], m["secs"], m["hud"]) for pid, m in out if pid == back.id and m["t"] == "effect"]
        self.assertEqual(effects, [("freeze", 19, "")])  # (10 s of the race played, then 1 s away)

    def test_a_game_that_comes_back_gets_what_is_under_way_again(self):
        self.room.shields.add("SACHA")
        self.assertEqual(len(self.now_of(self.hub.tick(), self.a)), 1)
        back, _ = self.come_back(self.a)
        self.assertEqual(self.now_of(self.hub.tick(), back), ["b:BOUCLIER : PROCHAIN MALUS BLOQUE"])

    def test_nothing_again_once_taken_back_run_out_or_reset(self):
        self.hub._effects(self.a, {"kind": "freeze", "secs": 30, "bonus": False, "label": "Gel", "hud": "MALUS : GEL"})
        self.hub.stop("RACE1", {"malus": self.room.maluses[-1]["id"]})
        self.hub._effects(self.a, {"kind": "fog", "secs": 5, "bonus": False, "label": "Brouillard", "hud": "MALUS : BROUILLARD"})
        self.clock.now += 6
        _, out = self.come_back(self.a)
        self.assertEqual([m for _, m in out if m["t"] == "effect"], [])
        self.hub._effects(self.b, {"kind": "speed", "factor": 2, "secs": 120, "hud": "BONUS TURBO"})
        self.hub.race_action("RACE1", "reset")
        self.assertEqual(self.room.timed, [])


if __name__ == "__main__":
    unittest.main()
