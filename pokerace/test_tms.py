"""The TM machine (tms.py): a kept bonus, the TM of the player's choice among their game's."""
import random
import unittest

import effects as fx
import server as relay
import tms
from test_strategy import Clock, slot


class TmTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(3), minutes=20)
        self.p = {n: self.hub.join("RACE1", n, "IREO")[0] for n in ("SACHA", "OLGA")}
        self.room = self.hub.rooms["RACE1"]
        for p in self.p.values():
            p.caps = set(fx.GAME_KINDS)
        # (A randomized ROM's TMs: TM01 Lance-Flammes, TM95 Éclair Croix, the rest Charge.)
        self.p["SACHA"].tms = [53] + [33] * 93 + [559]

    def items(self, name):
        return self.room.plays.inventory.get(name, [])

    def test_the_game_s_tms_are_checked(self):
        self.assertEqual(tms.check({"moves": [1] * 95}), [1] * 95)
        self.assertEqual(tms.check({"moves": [1] * 92}), [1] * 92)  # (Platinum, HeartGold, SoulSilver)
        for bad in ([1] * 94, [1] * 93, [1] * 94 + [560], [1] * 94 + [True], "x"):
            with self.assertRaises(tms.BadTms):
                tms.check({"moves": bad})
        self.assertEqual((tms.item(1), tms.item(92), tms.item(93), tms.item(95)), (328, 419, 618, 620))
        with self.assertRaises(ValueError):
            tms.item(96)  # (no HM: 420-425 are never given)

    def test_kept_then_the_chosen_tm_in_the_bag(self):
        self.hub.give("RACE1", "SACHA", slot("tm"))
        item = self.items("SACHA")[0]
        self.assertEqual(item["kind"], "tm")
        page = self.hub._plays_public(self.room)["tms"]["SACHA"]
        self.assertEqual([(o["tm"], o["name"], o["power"]) for o in page[:2]], [(95, "Éclair Croix", 100), (1, "Lance-Flammes", 95)])
        with self.assertRaisesRegex(relay.RaceError, "no such TM"):
            self.hub.play("RACE1", "SACHA", {"action": "use", "item": item["id"], "tm": 96})
        out = self.hub.play("RACE1", "SACHA", {"action": "use", "item": item["id"], "tm": 95})
        sent = [m for _, m in out if m["t"] == "effect"]
        self.assertEqual((sent[0]["kind"], sent[0]["item"], sent[0]["count"]), ("item", 620, 1))
        self.assertEqual(self.items("SACHA"), [])
        self.assertTrue(any("CT95 Éclair Croix" in e["text"] for e in self.room.log))

    def test_no_tm_from_a_game_that_did_not_say_them(self):
        self.hub.give("RACE1", "OLGA", slot("tm"))
        item = self.items("OLGA")[0]
        self.assertNotIn("OLGA", self.hub._plays_public(self.room)["tms"])
        with self.assertRaisesRegex(relay.RaceError, "TMs"):
            self.hub.play("RACE1", "OLGA", {"action": "use", "item": item["id"], "tm": 1})
        self.assertEqual(len(self.items("OLGA")), 1)  # (still kept)

    def test_a_fourth_generation_game_has_92(self):
        self.p["OLGA"].tms = [53] * 92
        self.hub.give("RACE1", "OLGA", slot("tm"))
        item = self.items("OLGA")[0]
        self.assertEqual(len(self.hub._plays_public(self.room)["tms"]["OLGA"]), 92)
        with self.assertRaisesRegex(relay.RaceError, "no such TM"):
            self.hub.play("RACE1", "OLGA", {"action": "use", "item": item["id"], "tm": 93})
        out = self.hub.play("RACE1", "OLGA", {"action": "use", "item": item["id"], "tm": 92})
        self.assertEqual([m["item"] for _, m in out if m["t"] == "effect"], [419])

    def test_a_game_that_cannot_never_gets_one(self):
        self.p["OLGA"].caps = set(fx.GAME_KINDS) - {"tm"}
        self.assertEqual(self.hub._odds(self.room, self.p["OLGA"])[slot("tm")], 0)


if __name__ == "__main__":
    unittest.main()
