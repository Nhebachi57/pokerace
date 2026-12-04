"""Tests for the wheel's lean on the story's progress: python -m unittest discover pokerace"""
import unittest

import effects as fx
import rules
import server as relay
import strategy


def share(odds):
    """The bonuses' share of the wheel."""
    return sum(w for i, w in enumerate(odds) if fx.SLOTS[i][0]) / sum(odds)


class TiltTest(unittest.TestCase):
    def test_ahead_gets_fewer_bonuses_behind_more(self):
        base = fx.default_odds()
        self.assertAlmostEqual(share(fx.tilt(base, 20)), share(base) - 0.25, places=2)
        self.assertAlmostEqual(share(fx.tilt(base, -20)), share(base) + 0.25, places=2)
        self.assertEqual(fx.tilt(base, 0), base)

    def test_never_past_the_bounds(self):
        self.assertAlmostEqual(share(fx.tilt(fx.default_odds(), 80)), 0.1, places=2)
        self.assertAlmostEqual(share(fx.tilt(fx.default_odds(), -80)), 0.9, places=2)

    def test_each_side_keeps_its_weights(self):
        tilted = fx.tilt(fx.default_odds(), -15)
        self.assertAlmostEqual(tilted[0] / tilted[1], fx.default_odds()[0] / fx.default_odds()[1], places=2)

    def test_never_the_wrong_way(self):
        # (The organiser's own odds already past a bound: a player behind gets no fewer bonuses.)
        odds = [w if bonus else 0.05 for bonus, w, _ in fx.SLOTS]
        self.assertGreater(share(odds), 0.9)
        self.assertGreaterEqual(share(fx.tilt(odds, -10)), share(odds) - 1e-9)

    def test_one_side_only_is_left_as_it_is(self):
        odds = [w if bonus else 0 for bonus, w, _ in fx.SLOTS]
        self.assertEqual(fx.tilt(odds, 30), odds)


class GapTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub()
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "IRIS", "PIERRE")}
        self.room = self.hub.rooms["RACE1"]

    def progress(self, **by_name):
        for name, value in by_name.items():
            self.p[name].state["progress"] = value

    def chance(self, name):
        return self.hub._bonus_chance(self.room, self.p[name])

    def base(self):
        """A player's chance with everyone as far along (the four are alike: no party, no badge)."""
        self.progress(SACHA=40, OLGA=40, IRIS=40, PIERRE=40)
        return self.chance("SACHA")

    def test_three_close_and_one_far_behind(self):
        base = self.base()
        self.progress(SACHA=50, OLGA=52, IRIS=48, PIERRE=20)
        leaders = [self.chance(n) for n in ("SACHA", "OLGA", "IRIS")]
        self.assertTrue(all(base - 15 < c < base for c in leaders), (base, leaders))
        self.assertGreater(self.chance("PIERRE"), base + 25)

    def test_one_far_ahead_and_three_behind(self):
        base = self.base()
        self.progress(SACHA=60, OLGA=30, IRIS=32, PIERRE=28)
        self.assertLess(self.chance("SACHA"), base - 25)
        self.assertTrue(all(base < self.chance(n) < base + 15 for n in ("OLGA", "IRIS", "PIERRE")))

    def test_the_mutator_sets_how_much_it_leans(self):
        base = self.base()
        self.progress(SACHA=60, OLGA=30, IRIS=32, PIERRE=28)
        normal = self.chance("SACHA")
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "lean": 0})
        self.assertEqual(self.chance("SACHA"), base)
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "lean": 3})
        self.assertLess(self.chance("SACHA"), normal)
        with self.assertRaises(ValueError):
            rules.check({**rules.DEFAULT, "lean": 7})

    def test_no_lean_until_two_games_say_theirs(self):
        before = self.hub._odds(self.room, self.p["SACHA"])
        self.progress(SACHA=60)
        self.assertEqual(self.hub._odds(self.room, self.p["SACHA"]), before)

    def test_a_nuzlocke_s_wheel_gives_one_revive_at_a_time(self):
        revive = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None).get("item") in fx.REVIVE_ITEMS)
        self.assertEqual(self.hub._odds(self.room)[revive], 1)
        self.p["SACHA"].state["badges"] = 4                       # (a tier whose revives are three)
        self.assertEqual(self.hub._prize(revive, self.p["SACHA"])["count"], 3)
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "mode": "nuzlocke"})
        self.assertEqual(self.hub._odds(self.room)[revive], fx.NUZLOCKE_REVIVE_WEIGHT)   # (as likely: 21 November 2026)
        # (One Rappel Max at every tier, never more: it brings a dead one back.)
        for badges in (0, 2, 4, 6, 8):
            self.p["SACHA"].state["badges"] = badges
            prize = self.hub._prize(revive, self.p["SACHA"])
            self.assertEqual((prize["item"], prize["count"], prize["label"]), (fx.MAX_REVIVE, 1, "1 × Rappel Max"))
        self.p["SACHA"].state["badges"] = 4
        # (Doubled, or an auction's two: one all the same.)
        sent = self.hub._effects(self.p["SACHA"], {**fx.doubled(fx.effect(revive, 4)), "bonus": True})
        self.assertEqual([m["count"] for _, m in sent if m.get("kind") == "item"], [1])
        # (And the pages say so: a doubled revive's label, an auction's lot.)
        self.assertEqual(self.hub._capped(self.room, fx.doubled(self.hub._prize(revive, self.p["SACHA"])))["label"], "1 × Rappel Max")
        lot = next(p for p in strategy.PRIZES if p.get("item") == fx.MAX_REVIVE)
        self.assertEqual(self.hub._capped(self.room, lot)["label"], "1 × Rappel Max")

    def test_the_master_ball_from_six_badges_of_eight_and_eight_of_sixteen(self):
        master = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None).get("item") == fx.MASTER_BALL)
        self.assertEqual(fx.default_odds()[master], min(w for w in fx.default_odds() if w))  # (the rarest slot)
        self.assertEqual(fx.effect(master, 6)["hud"], "BONUS +1 MASTER BALL")
        sacha = self.p["SACHA"]
        sacha.state["badges"] = 5
        self.assertEqual(self.hub._odds(self.room, sacha)[master], 0)
        sacha.state["badges"] = 6
        self.assertGreater(self.hub._odds(self.room, sacha)[master], 0)
        gold = self.hub.join("RACE2", "ETHAN", "IPKE")[0]                  # (HeartGold: 16 badges)
        gold.state["badges"] = 7
        self.assertEqual(self.hub._odds(self.hub.rooms["RACE2"], gold)[master], 0)
        gold.state["badges"] = 8
        self.assertGreater(self.hub._odds(self.hub.rooms["RACE2"], gold)[master], 0)

    def test_the_state_takes_the_progress(self):
        self.assertEqual(relay.check_state({"progress": 37}), {"progress": 37})
        with self.assertRaises(relay.ProtocolError):
            relay.check_state({"progress": 101})


if __name__ == "__main__":
    unittest.main()
