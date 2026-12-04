"""Tests for the watch on play outside the race: python -m unittest discover pokerace"""
import random
import unittest

import playtime
import rules
import server as relay
from test_effects import Clock


class WatchTest(unittest.TestCase):
    def test_play_beyond_the_races_time_is_counted(self):
        w = playtime.Watch()
        w.seen("SACHA", 1000, True)        # (where counting starts)
        w.give("SACHA", 60)
        w.seen("SACHA", 1060, True)
        self.assertEqual(w.report("SACHA"), {})
        w.seen("SACHA", 1060 + 300, True)  # five minutes the race did not give
        self.assertEqual(w.report("SACHA"), {"offrace": 300})

    def test_time_given_and_not_played_is_not_kept(self):
        w = playtime.Watch()
        w.seen("SACHA", 1000, True)
        w.give("SACHA", 600)               # ten minutes in the pause menu
        w.seen("SACHA", 1000, True)
        w.seen("SACHA", 1000 + 600, True)  # then ten minutes offline: seen all the same
        self.assertEqual(w.report("SACHA"), {"offrace": 600})

    def test_turbo_counts_double_while_it_runs(self):
        w = playtime.Watch()
        w.seen("SACHA", 0, True)
        w.speed("SACHA", 2, 120)
        for _ in range(4):
            w.give("SACHA", 60)            # two minutes of turbo, then two of normal play
        w.seen("SACHA", 120 * 2 + 120, True)
        self.assertEqual(w.report("SACHA"), {})

    def test_an_older_save_is_shown_and_counting_goes_on_from_it(self):
        w = playtime.Watch()
        w.seen("SACHA", 5000, True)
        w.seen("SACHA", 5010, True)
        w.seen("SACHA", 5005, True)        # (a few seconds: the timing, not shown)
        self.assertEqual(w.report("SACHA"), {})
        w.seen("SACHA", 4700, True)
        self.assertEqual(w.report("SACHA"), {"back": 305})
        w.give("SACHA", 30)
        w.seen("SACHA", 4730, True)
        self.assertEqual(w.report("SACHA"), {"back": 305})

    def test_turbo_time_waits_for_the_game_to_use_it(self):
        w = playtime.Watch()
        w.seen("SACHA", 0, True)
        w.speed("SACHA", 2, 120)
        w.give("SACHA", 40)
        w.seen("SACHA", 0, True)           # forty seconds in the pause menu: the turbo waits too
        w.give("SACHA", 120)
        w.seen("SACHA", 240, True)
        self.assertEqual(w.report("SACHA"), {})

    def test_before_the_race_nothing_counts(self):
        w = playtime.Watch()
        w.seen("SACHA", 100, False)
        w.seen("SACHA", 5000, False)
        w.seen("SACHA", 5000, True)
        self.assertEqual(w.report("SACHA"), {})


class HubWatchTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3))
        self.a = self.hub.join("RACE1", "SACHA", "CPUE")[0]
        self.room = self.hub.rooms["RACE1"]

    def run_for(self, seconds):
        for _ in range(int(seconds)):
            self.clock.now += 1
            self.hub.tick()

    def test_the_games_are_told_the_locks(self):
        self.hub.race_action("RACE1", "start")
        self.assertEqual(self.hub._race_message(self.room, self.a)["locked"], 1)
        run = self.room.run
        self.hub.race_action("RACE1", "reset")                       # a new race: the auto-saves are not its
        self.assertNotEqual(self.hub._race_message(self.room, self.a)["run"], run)
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "locks": False})
        self.assertNotIn("locked", self.hub._race_message(self.room, self.a))

    def test_the_games_are_told_the_organisers_time(self):
        self.hub.wall = lambda: 1793000000
        self.assertEqual(self.hub._race_message(self.room, self.a)["clock"], 1793000000)
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "same_time": False})
        self.assertNotIn("clock", self.hub._race_message(self.room, self.a))

    def test_play_while_the_episode_waits_is_shown(self):
        self.hub.update(self.a, {"playtime": 3600})  # (idle: where counting starts)
        self.hub.race_action("RACE1", "start")
        self.run_for(60)
        self.hub.update(self.a, {"playtime": 3660})
        self.hub.race_action("RACE1", "pause")
        self.run_for(300)
        self.hub.update(self.a, {"playtime": 3660 + 300})  # played on through the pause
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][0]["watch"], {"offrace": 300})

    def test_in_a_bug_pause_every_game_plays_and_the_clock_waits(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "speed": 2})
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.run_for(60)
        race, out = self.hub.race_action("RACE1", "bug")
        self.assertEqual((race["state"], race["bug"]), ("paused", True))
        told = dict(out)[self.a.id]
        self.assertEqual(told["state"], "duel")   # (the game runs, its clock still)
        self.assertNotIn("duel", told)            # (no duel named: the game keeps the race's speed)
        self.assertEqual(told["speed"], 2)
        self.run_for(300)
        self.hub.update(self.a, {"playtime": 120 + 600})  # played through it at the race's x2: not outside the race
        self.assertEqual(self.room.watch.report("SACHA"), {})
        self.assertEqual(self.room.race.left(), 1140.0)
        self.assertTrue(self.hub.snapshot()["rooms"][0]["race"]["bug"])
        self.hub.race_action("RACE1", "start")
        self.assertEqual(self.hub._race_message(self.room, self.a)["state"], "running")

    def test_a_bug_pause_during_a_duel_is_x1_for_every_game(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "speed": 2})
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.room.duels.append(relay.duels.Duel(1, "OLGA", against="LEON"))
        self.hub.race_action("RACE1", "bug")
        self.assertEqual(self.hub._race_message(self.room, self.a)["duel"], "OLGA VS LEON")  # (named: x1, multiplayer.h)
        self.run_for(300)
        self.hub.update(self.a, {"playtime": 600})                  # played at x2 all the same
        self.assertEqual(self.room.watch.report("SACHA"), {"offrace": 300})

    def test_a_turbo_bonus_is_the_races_time(self):
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.hub._effects(self.a, {"kind": "speed", "factor": 2, "secs": 120, "hud": "BONUS TURBO X2 2 MIN"})
        self.run_for(120)
        self.hub.update(self.a, {"playtime": 240})
        self.assertEqual(self.room.watch.report("SACHA"), {})

    def test_a_game_away_from_the_relay_is_given_the_episodes_time(self):
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.hub.leave(self.a)                        # the link lost: the game plays on a while
        self.run_for(300)
        self.a = self.hub.join("RACE1", "SACHA", "CPUE")[0]
        self.hub.update(self.a, {"playtime": 300})
        self.assertEqual(self.room.watch.report("SACHA"), {})

    def test_the_games_speed_is_the_races_time_and_a_duel_its_own(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "speed": 2})
        self.assertEqual(self.hub._race_message(self.room, self.a)["speed"], 2)
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.run_for(60)
        self.hub.update(self.a, {"playtime": 120})            # a minute at x2: two of the game's
        self.assertEqual(self.room.watch.report("SACHA"), {})
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "speed": 1})
        self.assertNotIn("speed", self.hub._race_message(self.room, self.a))
        with self.assertRaises(Exception):
            self.hub.set_rules("RACE1", {**rules.DEFAULT, "speed": 5})

    def test_without_the_locks_nothing_is_watched(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "locks": False})
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.hub.update(self.a, {"playtime": 5000})
        self.assertEqual(self.room.watch.report("SACHA"), {})

    def test_a_new_race_forgets(self):
        self.hub.update(self.a, {"playtime": 0})
        self.hub.race_action("RACE1", "start")
        self.hub.update(self.a, {"playtime": 5000})
        self.hub.race_action("RACE1", "reset")
        self.assertEqual(self.room.watch.report("SACHA"), {})


if __name__ == "__main__":
    unittest.main()
