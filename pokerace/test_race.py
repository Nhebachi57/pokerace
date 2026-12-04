"""Tests for the episodes' timer: python -m unittest discover pokerace"""
import unittest

import server as relay
from race import Race, RaceError


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RaceTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.race = Race(20, self.clock)

    def test_an_episode_runs_pauses_and_runs_out(self):
        self.assertEqual(self.race.snapshot(), {"state": "idle", "ep": 0, "left": 1200000, "total": 1200000})
        self.race.start()
        self.clock.now += 300
        self.race.pause()
        self.clock.now += 1000  # paused time does not count
        self.assertEqual(self.race.snapshot()["left"], 900000)
        self.race.start()
        self.clock.now += 899
        self.assertFalse(self.race.tick())
        self.clock.now += 1
        self.assertTrue(self.race.tick())
        self.assertEqual((self.race.state, self.race.episode, self.race.left()), ("over", 1, 0.0))
        self.assertTrue(self.race.holding)
        self.race.start()  # the next episode, from the full length
        self.assertEqual((self.race.state, self.race.episode, self.race.left()), ("running", 2, 1200.0))

    def test_a_bug_pause_stops_the_clock_and_holds_no_game(self):
        self.race.start()
        self.clock.now += 60
        self.race.bug_pause()                    # from a running episode: the clock stops...
        self.clock.now += 500
        self.assertEqual((self.race.state, self.race.left(), self.race.holding), ("paused", 1140.0, False))
        self.assertTrue(self.race.snapshot()["bug"])
        self.race.pause()                        # ...and a plain pause holds the games again
        self.assertEqual((self.race.bug, self.race.holding), (False, True))
        self.assertNotIn("bug", self.race.snapshot())
        self.race.bug_pause()                    # from a pause too
        self.race.start()                        # the episode goes on where it was
        self.assertEqual((self.race.state, self.race.bug, self.race.left()), ("running", False, 1140.0))
        self.race.bug_pause()
        self.race.reset()
        self.assertFalse(self.race.bug)
        with self.assertRaises(RaceError):       # no episode under way: nothing to pause
            self.race.bug_pause()

    def test_reset_and_duration(self):
        self.race.start()
        self.clock.now += 60
        self.race.set_minutes(5)  # keeps what was played
        self.assertEqual(self.race.left(), 240.0)
        self.race.reset()
        self.assertEqual((self.race.state, self.race.episode), ("idle", 0))
        for bad in (0, 500, "20", True, None):
            with self.subTest(minutes=bad), self.assertRaises(RaceError):
                self.race.set_minutes(bad)

    def test_the_organiser_puts_the_race_where_it_was(self):
        # After a restart: episode 3 with 12:34 to play, waiting for the organiser.
        self.race.set_position(3, 754)
        self.assertEqual((self.race.state, self.race.episode, self.race.left()), ("paused", 3, 754.0))
        self.assertTrue(self.race.holding)
        self.race.start()                                   # the same episode goes on
        self.clock.now += 54
        self.assertEqual((self.race.episode, self.race.left()), (3, 700.0))
        self.race.set_position(4, 600)                      # while it runs: it runs on from there
        self.assertEqual((self.race.state, self.race.episode, self.race.left()), ("running", 4, 600.0))
        self.clock.now += 600
        self.assertTrue(self.race.tick())
        self.race.set_position(2, 0)                        # no time left: that episode is over
        self.assertEqual((self.race.state, self.race.episode), ("over", 2))
        self.race.start()
        self.assertEqual((self.race.episode, self.race.left()), (3, 1200.0))
        for episode, left in ((0, 60), (1000, 60), (True, 60), ("3", 60), (3, -1), (3, 1201), (3, float("nan")), (3, None)):
            with self.subTest(episode=episode, left=left), self.assertRaises(RaceError):
                self.race.set_position(episode, left)

    def test_wrong_moves(self):
        with self.assertRaises(RaceError):
            self.race.pause()
        self.race.start()
        with self.assertRaises(RaceError):
            self.race.start()


class HubRaceTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock)
        self.hub.wall = lambda: 1793000000

    def test_the_organiser_tells_the_room_and_the_end_is_announced(self):
        a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.hub.set_rules("RACE1", {**relay.rules_mod.DEFAULT, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})  # (no random event: test_episodes)
        race, out = self.hub.race_action("race1", "start")
        self.assertEqual(race["state"], "running")
        self.assertEqual(out, [(a.id, {"t": "race", "state": "running", "ep": 1, "left": 1200000, "total": 1200000, "locked": 1,
                                       "run": self.hub.rooms["RACE1"].run, "clock": 1793000000, "speed": 2})])
        self.clock.now += 1200
        out = self.hub.tick()
        self.assertEqual(out[0][1]["state"], "over")
        self.assertEqual(self.hub.tick(), [])  # announced once

    def test_the_wheels_turn_for_every_player_at_once_when_an_episode_ends(self):
        players = [self.hub.join("RACE1", name, "CPUE")[0] for name in ("SACHA", "OLGA", "KENJI")]
        self.hub.race_action("RACE1", "start")
        self.clock.now += 1200
        out = self.hub.tick()
        spins = self.hub.rooms["RACE1"].spins
        self.assertEqual([s["player"] for s in spins], ["SACHA", "OLGA", "KENJI"])  # together
        wheels = {pid: m for pid, m in out if m["t"] == "wheel"}
        self.assertEqual(set(wheels), {p.id for p in players})                       # each game its own
        for p, s in zip(players, spins):                                             # with its own result
            w = wheels[p.id]
            self.assertEqual(w["slots"].split("|")[w["i"]].split(":", 2)[2], relay.fx.effect(s["i"], None)["hud"])
        self.clock.now += relay.WHEEL_SECONDS
        self.assertLessEqual(set(wheels), {pid for pid, m in self.hub.tick() if m["t"] == "effect"})
        self.clock.now += 60
        self.hub.tick()
        self.assertEqual(len([s for s in spins if not s.get("double")]), 3)          # once an episode (Double ou rien aside)

    def test_the_time_left_is_said_now_and_then(self):
        self.hub.join("RACE1", "SACHA", "CPUE")
        self.hub.race_action("RACE1", "start")
        self.clock.now += relay.RACE_SYNC_SECONDS
        self.assertEqual(len(self.hub.tick()), 1)

    def test_a_race_under_way_keeps_its_room(self):
        a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.hub.race_action("RACE1", "start")
        self.hub.leave(a)
        self.assertIn("RACE1", self.hub.rooms)
        _, out = self.hub.join("RACE1", "SACHA", "CPUE")  # back in the same episode
        self.assertEqual(out[1][1]["ep"], 1)

    def test_the_games_are_told_where_the_race_is_put(self):
        a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        race, out = self.hub.race_action("RACE1", "set", episode=3, left=754)
        self.assertEqual((race["state"], race["ep"], race["left"]), ("paused", 3, 754000))
        self.assertEqual(out, [(a.id, {"t": "race", "state": "paused", "ep": 3, "left": 754000, "total": 1200000, "locked": 1,
                                       "run": self.hub.rooms["RACE1"].run, "clock": 1793000000, "speed": 2})])
        with self.assertRaises(RaceError):
            self.hub.race_action("RACE1", "set", episode=3, left=5000)

    def test_the_organiser_can_make_a_room_first(self):
        self.hub.race_action("NEW1", "duration", 10)
        self.assertEqual(self.hub.rooms["NEW1"].race.duration, 600)
        self.hub.join("NEW1", "SACHA", "IREO")  # its first player sets its game
        self.assertEqual(self.hub.rooms["NEW1"].game, "IREO")
        with self.assertRaises(RaceError):
            self.hub.race_action("x", "start")
        with self.assertRaises(RaceError):
            self.hub.race_action("NEW1", "explode")


if __name__ == "__main__":
    unittest.main()
