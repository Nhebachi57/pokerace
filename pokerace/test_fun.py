"""Tests for the wheel's fun slots on the relay: python -m unittest discover pokerace"""
import unittest

import effects as fx
import server as relay


def slot(kind):
    return next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == kind)


class FunTest(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]
        self.hub = relay.Hub(clock=lambda: self.now[0])
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "IRIS")}
        self.room = self.hub.rooms["RACE1"]
        self.hub.set_rules("RACE1", {**relay.rules_mod.DEFAULT, "stock": False})  # (the mirror at once, not kept for later)

    def give(self, name, kind):
        return self.hub.give("RACE1", name, slot(kind))[1]

    def to(self, out, name):
        return [m for pid, m in out if pid == self.p[name].id]

    def later(self, seconds):
        self.now[0] += seconds
        return self.hub.tick()

    def test_double_or_nothing_doubles_a_bonus(self):
        odds = [0] * len(fx.SLOTS)
        odds[0] = odds[slot("double")] = 1  # (the second spin can only land on the money)
        self.hub.set_odds(odds)
        out = self.give("SACHA", "double")
        self.assertEqual([m["t"] for m in self.to(out, "SACHA")], ["wheel", "effect"])  # (the wheel again, and its words)
        money = [m for m in self.to(self.later(relay.WHEEL_SECONDS + 1), "SACHA") if m["t"] == "effect"]
        self.assertEqual(money[0]["amount"], 2 * fx.effect(0, None)["amount"])

    def test_double_or_nothing_calls_a_malus_off(self):
        odds = [0] * len(fx.SLOTS)
        odds[slot("freeze")] = odds[slot("double")] = 1
        self.hub.set_odds(odds)
        self.room.shields.add("SACHA")
        self.give("SACHA", "double")
        given = [m for m in self.to(self.later(relay.WHEEL_SECONDS + 1), "SACHA") if m["t"] == "effect"]
        self.assertEqual([m["kind"] for m in given], ["note"])
        self.assertIn("SACHA", self.room.shields)  # (no malus came: the shield is still there)

    def test_the_mirror_sends_a_rivals_malus_back(self):
        self.give("SACHA", "mirror")
        out = self.give("OLGA", "rivals_freeze")
        self.assertEqual([m["kind"] for m in self.to(out, "OLGA") if m["kind"] == "freeze"], ["freeze"])
        self.assertNotIn("freeze", [m["kind"] for m in self.to(out, "SACHA")])
        self.assertNotIn("SACHA", self.room.mirrors)

    def test_the_mirror_sends_a_wheel_malus_to_a_rival_once(self):
        self.give("SACHA", "mirror")
        self.give("OLGA", "mirror")
        self.give("IRIS", "mirror")
        out = self.give("SACHA", "freeze")
        frozen = [n for n in ("SACHA", "OLGA", "IRIS") if any(m["kind"] == "freeze" for m in self.to(out, n))]
        self.assertEqual(len(frozen), 1)
        self.assertNotEqual(frozen, ["SACHA"])

    def test_the_night_lasts_an_episode(self):
        out = self.give("SACHA", "night")
        self.assertEqual(self.to(out, "SACHA")[0]["secs"], round(self.room.race.duration))

    def test_the_wheel_offers_what_each_game_can_do(self):
        odds = lambda name: self.hub._odds(self.room, self.p[name])
        self.assertEqual(odds("SACHA")[slot("rare")], 0)  # (a game of before: the slots of its time)
        self.assertGreater(odds("SACHA")[slot("money")], 0)
        self.p["SACHA"].caps = relay.check_caps({"kinds": ["rare", "flip"]})  # (a game that knows no save data)
        self.assertGreater(odds("SACHA")[slot("rare")], 0)
        self.assertEqual(odds("SACHA")[slot("money")], 0)
        self.assertEqual(odds("SACHA")[slot("steal")], 0)
        self.assertGreater(odds("SACHA")[slot("shield")], 0)  # (the relay's own: any game)
        with self.assertRaises(relay.ProtocolError):
            relay.check_caps({"kinds": "rare"})

    def test_the_game_is_told_where_a_catch_is_possible(self):
        here = lambda out: [m["here"] for pid, m in out if pid == self.p["SACHA"].id and m["t"] == "catch"]
        self.assertEqual(here(self.hub.update(self.p["SACHA"], {"map": 16})), [1])  # (classic: anywhere, said once)
        self.assertEqual(here(self.hub.update(self.p["SACHA"], {"map": 17})), [])
        self.hub.set_rules("RACE1", {**relay.rules_mod.DEFAULT, "mode": "nuzlocke"})
        out = self.hub.encounter(self.p["SACHA"], {"pid": 7, "species": 396, "map": 17, "shiny": 0, "roamer": 0, "balls": 1})
        self.assertEqual(here(out), [0])  # (the zone's first catch is now past: said at once)
        self.assertEqual(here(self.hub.update(self.p["SACHA"], {"map": 17})), [])
        self.assertEqual(here(self.hub.update(self.p["SACHA"], {"map": 3})), [1])  # (another zone)

    def test_no_healing_is_a_game_s_own(self):
        out = self.give("SACHA", "noheal")
        self.assertEqual([(m["kind"], m["secs"]) for m in self.to(out, "SACHA")], [("noheal", 600)])  # (its game counts it down)
        self.assertEqual(self.hub._odds(self.room, self.p["SACHA"])[slot("noheal")], 0)  # (a game of before cannot)
        self.p["SACHA"].caps = relay.check_caps({"kinds": ["noheal"]})
        self.assertGreater(self.hub._odds(self.room, self.p["SACHA"])[slot("noheal")], 0)

    def test_the_pokemon_invasion_is_a_game_s_own(self):
        out = self.give("SACHA", "parade")
        self.assertEqual([(m["kind"], m["secs"]) for m in self.to(out, "SACHA")], [("parade", 90)])  # (its game counts it down)
        self.assertEqual(self.hub._odds(self.room, self.p["SACHA"])[slot("parade")], 0)  # (a game without its ROM's sprites cannot)
        self.p["SACHA"].caps = relay.check_caps({"kinds": ["parade"]})
        self.assertGreater(self.hub._odds(self.room, self.p["SACHA"])[slot("parade")], 0)

    def test_the_shiny_is_the_rarest_and_the_soul_links_both(self):
        self.assertEqual(fx.default_odds()[slot("shiny")], min(w for w in fx.default_odds() if w > 0))
        self.hub.set_rules("RACE1", {**relay.rules_mod.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "stock": False,
                                     "teams": {"A": ["SACHA", "OLGA"], "B": ["IRIS"]}})
        out = self.give("SACHA", "shiny")
        self.assertEqual([m["kind"] for m in self.to(out, "SACHA")], ["shiny"])
        self.assertEqual([m["kind"] for m in self.to(out, "OLGA")], ["shiny"])  # (the linked teammate's too)
        self.assertEqual(self.to(out, "IRIS"), [])

    def test_doubled(self):
        self.assertEqual(fx.doubled({"kind": "item", "item": 4, "count": 5, "label": "5 × Poké Ball", "hud": "BONUS +5 POKE BALLS"})["count"], 10)


if __name__ == "__main__":
    unittest.main()
