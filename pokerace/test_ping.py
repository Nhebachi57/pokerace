"""Tests for each game's ping to the relay, drawn at the bottom right: python -m unittest discover pokerace"""
import random
import unittest

import server as relay
from test_effects import Clock


class PingTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3))
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.b, _ = self.hub.join("RACE1", "OLGA", "CPUE")
        self.a.caps, self.b.caps = {"ping"}, set()  # (OLGA's game: one of before)

    def sent(self, out, player, kind):
        return [m for pid, m in out if pid == player.id and m["t"] == kind]

    def test_a_ping_every_two_seconds_to_the_games_that_answer(self):
        self.clock.now += relay.PING_SECONDS
        out = self.hub.tick()
        self.assertEqual(len(self.sent(out, self.a, "ping")), 1)
        self.assertEqual(self.sent(out, self.b, "ping"), [])
        self.assertEqual(self.sent(self.hub.tick(), self.a, "ping"), [])  # (not again at once)

    def test_the_answer_times_it_and_the_room_gets_the_list(self):
        self.clock.now += relay.PING_SECONDS
        n = self.sent(self.hub.tick(), self.a, "ping")[0]["n"]
        self.clock.now += 0.042
        self.hub.pong(self.a, {"t": "pong", "n": n})
        self.assertEqual(self.a.ping, 42)
        self.clock.now += relay.PING_SECONDS
        self.assertEqual(self.sent(self.hub.tick(), self.a, "pings")[0]["rows"], "%d:SACHA:42" % self.a.id)

    def test_a_late_or_bad_pong(self):
        self.hub.pong(self.a, {"t": "pong", "n": int(self.clock.now * 1000) - relay.MAX_PING_MS - 1})
        self.assertIsNone(self.a.ping)  # (too late: not counted)
        with self.assertRaises(relay.ProtocolError):
            self.hub.pong(self.a, {"t": "pong", "n": "soon"})


if __name__ == "__main__":
    unittest.main()
