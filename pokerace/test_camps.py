"""Tests for a camp's GAME OVER and its new start (camps.py): python -m unittest discover pokerace"""
import unittest

import bingo
import camps
import rules
import server as relay
import strategy
from race import RaceError

SOUL_LINK = {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["ONDINE"]},
             "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0}


def mon(species, hp, pid, met):
    return [species, 5, hp, 20, 0, 0, pid, met]


def told(out, pid, on):
    return (pid, {"t": "gameover", "on": on}) in out


class TeamAwayTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub()
        self.p = {n: self.hub.join("RACE1", n, "IREO")[0] for n in ("SACHA", "OLGA", "ONDINE")}
        self.hub.set_rules("RACE1", SOUL_LINK)
        self.room = self.hub.rooms["RACE1"]

    def test_a_player_who_goes_leaves_their_team_and_gets_it_back_on_return(self):
        self.hub.leave(self.p["OLGA"])
        self.assertEqual((self.room.rules["teams"], self.room.away), ({"A": ["SACHA"], "B": ["ONDINE"]}, {"OLGA": "A"}))
        self.assertEqual(self.hub.saved_rules["RACE1"]["teams"]["A"], ["SACHA", "OLGA"])  # (the organiser's, untouched)
        self.hub.join("RACE1", "OLGA", "IREO")
        self.assertEqual((self.room.rules["teams"], self.room.away), ({"A": ["SACHA", "OLGA"], "B": ["ONDINE"]}, {}))
        self.assertIn("OLGA revenu dans l'équipe A", self.room.log[-1]["text"])

    def test_a_place_taken_meanwhile_is_not_given_back(self):
        self.hub.leave(self.p["OLGA"])
        self.hub.join("RACE1", "IRIS", "IREO")
        self.hub.set_rules("RACE1", {**SOUL_LINK, "teams": {"A": ["SACHA", "IRIS"], "B": ["ONDINE"]}})
        self.hub.join("RACE1", "OLGA", "IREO")
        self.assertEqual(self.room.rules["teams"], {"A": ["SACHA", "IRIS"], "B": ["ONDINE"]})
        self.assertIn("pleine", self.room.log[-1]["text"])


class GameOverTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub()
        self.p = {n: self.hub.join("RACE1", n, "IREO")[0] for n in ("SACHA", "OLGA", "ONDINE")}
        self.hub.set_rules("RACE1", SOUL_LINK)
        self.room = self.hub.rooms["RACE1"]
        for name, play in (("SACHA", 5000), ("OLGA", 5200), ("ONDINE", 4000)):
            self.hub.update(self.p[name], {"playtime": play, "badges": 2})
        # (Route 1 for both: SACHA's Ouisticram linked with OLGA's Tiplouf.)
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [mon(390, 20, 1, 16)]})
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(393, 20, 11, 16)]})

    def wipe(self):
        """OLGA's Tiplouf falls, and SACHA's linked Ouisticram with it: none left in team A."""
        return self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(393, 0, 11, 16)]})

    def test_a_camp_with_all_its_pokemon_dead_is_told_game_over(self):
        out = self.wipe()
        self.assertTrue(told(out, self.p["SACHA"].id, 1) and told(out, self.p["OLGA"].id, 1))
        self.assertFalse(told(out, self.p["ONDINE"].id, 1))
        self.assertEqual(self.hub.snapshot()["rooms"][0]["over"], {"SACHA": True, "OLGA": True})
        self.assertTrue(any("GAME OVER" in line["text"] for line in self.room.log))
        # (Told once: the next party of the dead changes nothing.)
        self.assertFalse(told(self.wipe(), self.p["SACHA"].id, 1))

    def test_not_while_one_can_still_fight(self):
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [mon(390, 20, 1, 16), mon(396, 20, 2, 18)]})
        out = self.wipe()
        self.assertFalse(told(out, self.p["SACHA"].id, 1))
        self.assertEqual(self.room.over, {})

    def test_not_while_a_revive_waits_in_a_bag(self):
        self.room.tracker.given["SACHA"] = 1
        self.assertFalse(told(self.wipe(), self.p["OLGA"].id, 1))

    def test_not_outside_a_nuzlocke(self):
        self.hub.set_rules("RACE1", {**SOUL_LINK, "mode": "classic"})
        self.assertFalse(told(self.wipe(), self.p["OLGA"].id, 1))

    def test_a_camp_in_1v1_is_its_player_alone(self):
        self.hub.set_rules("RACE1", {**SOUL_LINK, "mode": "nuzlocke", "format": "1v1"})
        out = self.wipe()
        self.assertTrue(told(out, self.p["OLGA"].id, 1))
        self.assertFalse(told(out, self.p["SACHA"].id, 1))  # (her Ouisticram lives: no Soul-Link here)
        self.assertEqual(self.room.over, {"OLGA": True})

    def test_the_lost_game_started_again_is_told_after_its_first_state(self):
        self.wipe()
        self.hub.leave(self.p["SACHA"])
        again, out = self.hub.join("RACE1", "SACHA", "IREO")
        self.assertFalse(told(out, again.id, 1))  # (not before its save is known: it may be a new one)
        self.assertTrue(told(self.hub.update(again, {"playtime": 5000, "badges": 2}), again.id, 1))
        self.assertFalse(told(self.hub.update(again, {"playtime": 5000, "badges": 2}), again.id, 1))

    def test_a_blank_save_starts_its_player_again(self):
        self.wipe()
        self.hub.leave(self.p["SACHA"])
        again, _ = self.hub.join("RACE1", "SACHA", "IREO")
        out = self.hub.update(again, {"playtime": 40, "badges": 0})
        self.assertFalse(told(out, again.id, 1))
        self.assertTrue(told(out, again.id, 0))
        self.assertNotIn("SACHA", self.room.tracker.mons)
        # (Her teammate, still on the lost game, starts again with her: the old run's links go.)
        self.assertNotIn("OLGA", self.room.tracker.mons)
        self.assertEqual(self.room.over, {"OLGA": True})  # (still frozen till OLGA changes ROM too)
        self.hub.set_party(again, {"t": "party", "mons": [mon(495, 20, 21, 16)]})  # (a new starter)
        self.hub.leave(self.p["OLGA"])
        olga, _ = self.hub.join("RACE1", "OLGA", "IRDO")
        self.assertTrue(told(self.hub.update(olga, {"playtime": 10, "badges": 0}), olga.id, 0))
        self.assertEqual(self.room.over, {})
        self.assertIn(21, self.room.tracker.mons["SACHA"])  # (SACHA's new run kept)
        self.assertTrue(any("nouvelle partie" in line["text"] for line in self.room.log))

    def test_a_grid_goes_on_over_a_new_run(self):
        self.hub.race_action("RACE1", "start")
        local = [{"kind": "weak", "n": 3}, {"kind": "box", "n": 2}, {"kind": "place", "zone": "Route 4", "n": 2},
                 {"kind": "town", "zone": "Aspertia City", "n": 1}]
        others = [{"kind": "walk", "n": 900 + i} for i in range(12)]
        for name, mate in (("SACHA", "OLGA"), ("OLGA", "SACHA")):
            self.room.plays.missions[name] = {
                "kind": "bingo", "text": "Bingo", "episode": self.room.race.episode, "done": False, "cells": local + others,
                "start": {"mate": mate, "weak": [1], "strong": [], "box": [2], "home": {}, "theirs": [11], "details": {}},
                "got": {**bingo.fresh(), "walk": 50}}
        self.wipe()
        self.hub.leave(self.p["SACHA"])
        again, _ = self.hub.join("RACE1", "SACHA", "IREO")
        self.hub.update(again, {"playtime": 40, "badges": 0})
        grid = self.room.plays.missions["SACHA"]
        self.assertEqual(grid["cells"][:4], local)  # (as it was till the new run has a Pokemon)
        self.hub.set_party(again, {"t": "party", "mons": [mon(495, 20, 21, 16)]})
        cells = grid["cells"]
        self.assertEqual(cells[4:], others)  # (the same grid, its old run's cells changed)
        self.assertFalse({c["kind"] for c in cells} & strategy.LOCAL)
        self.assertEqual(self.room.plays.missions["OLGA"]["cells"], cells)  # (one grid for both)
        self.assertEqual((grid["got"]["walk"], grid["start"]["weak"], "again" in grid), (50, [], False))
        self.assertEqual(self.room.plays.missions["OLGA"]["start"]["theirs"], [21])
        self.assertTrue(any("grille continue" in line["text"] for line in self.room.log))

    def test_an_older_save_is_no_blank_save(self):
        self.wipe()
        self.hub.update(self.p["SACHA"], {"playtime": 3000, "badges": 1})
        self.assertIn("SACHA", self.room.tracker.mons)
        self.assertEqual(self.room.over, {"SACHA": True, "OLGA": True})

    def test_without_the_switch_the_organiser_does_it(self):
        self.hub.set_rules("RACE1", {**SOUL_LINK, "new_save": False})
        self.wipe()
        self.hub.update(self.p["SACHA"], {"playtime": 40, "badges": 0})
        self.assertIn("SACHA", self.room.tracker.mons)
        self.assertEqual(self.room.over, {"SACHA": True, "OLGA": True})

    def test_the_organiser_lifts_a_game_over_and_the_dead_stay_dead(self):
        self.wipe()
        answer, out = self.hub.camp_action("RACE1", "A", "lift")
        self.assertTrue(told(out, self.p["SACHA"].id, 0) and told(out, self.p["OLGA"].id, 0))
        self.assertEqual(self.room.over, {"SACHA": False, "OLGA": False})
        self.assertTrue(self.room.tracker.mons["SACHA"][1].dead)
        self.assertFalse(told(self.wipe(), self.p["OLGA"].id, 1))  # (not told again while still lost)
        self.assertEqual(answer["players"], ["SACHA", "OLGA"])

    def test_the_organiser_starts_a_camp_again(self):
        self.wipe()
        _, out = self.hub.camp_action("RACE1", "A", "reset")
        self.assertTrue(told(out, self.p["SACHA"].id, 0) and told(out, self.p["OLGA"].id, 0))
        self.assertEqual(self.room.over, {})
        self.assertFalse({"SACHA", "OLGA"} & set(self.room.tracker.mons))
        self.assertIn("ONDINE", self.room.watch.players)  # (the other camp untouched)
        self.assertNotIn("SACHA", self.room.watch.players)  # (no save loaded again to show)

    def test_a_1v1_camp_is_named_by_its_player(self):
        self.hub.set_rules("RACE1", {**SOUL_LINK, "mode": "nuzlocke", "format": "1v1"})
        self.wipe()
        answer, _ = self.hub.camp_action("RACE1", "OLGA", "lift")
        self.assertEqual(answer["players"], ["OLGA"])

    def test_bad_requests(self):
        for camp, action in (("C", "lift"), ("A", "explode"), ("NOBODY", "reset")):
            with self.assertRaises(RaceError):
                self.hub.camp_action("RACE1", camp, action)

    def test_the_new_save_switch_is_on_by_default(self):
        self.assertTrue(rules.check(rules.DEFAULT)["new_save"])
        with self.assertRaises(ValueError):
            rules.check({**rules.DEFAULT, "new_save": "yes"})

    def test_a_blank_save_needs_a_play_time_gone_back(self):
        self.assertTrue(camps.blank_save(5000, {"playtime": 40, "badges": 0}))
        self.assertFalse(camps.blank_save(None, {"playtime": 40, "badges": 0}))       # (nothing known before)
        self.assertFalse(camps.blank_save(50, {"playtime": 40, "badges": 0}))         # (a second or two)
        self.assertFalse(camps.blank_save(5000, {"playtime": 4000, "badges": 0}))     # (an older save)
        self.assertFalse(camps.blank_save(5000, {"playtime": 40, "badges": 1}))


if __name__ == "__main__":
    unittest.main()
