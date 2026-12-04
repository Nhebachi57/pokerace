"""Tests for the Pal Pad filled by the race: python -m unittest discover pokerace"""
import random
import unittest

import palpad
import server as relay
from test_effects import Clock

GAMECODE = 0x4952414A  # (Black 2's DWCUserData: "JARI" in memory)


class FriendKeyTest(unittest.TestCase):
    def test_the_games_own_key(self):
        # (A Pal Pad of the 21 November race: profile 0x23FDB8F3 typed in as 1B 23FDB8F3.)
        self.assertEqual(palpad.friend_key(0x23FDB8F3, GAMECODE), 0x1B23FDB8F3)
        self.assertEqual(palpad.friend_code(0x1B23FDB8F3), "1165-6794-7507")

    def test_a_bad_profile_is_refused(self):
        for msg in ({"pid": 0, "gc": GAMECODE}, {"pid": "1", "gc": GAMECODE}, {"pid": 5, "gc": -1}, {"pid": True, "gc": 1}, {}):
            self.assertIsNone(palpad.check_wifi(msg))


class HubPalPadTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(3))
        self.p = {n: self.hub.join("RACE1", n, "IREO")[0] for n in ("SACHA", "OLGA", "KENJI")}
        for name in ("SACHA", "OLGA"):
            self.p[name].caps = {"palpad"}

    def test_a_code_reaches_the_other_games_that_take_it(self):
        out = self.hub.set_wifi(self.p["KENJI"], {"t": "wifi", "pid": 0x23FDB8F3, "gc": GAMECODE})
        self.assertEqual(sorted(pid for pid, _ in out), sorted([self.p["SACHA"].id, self.p["OLGA"].id]))
        self.assertTrue(all(m == {"t": "palpad", "friends": "KENJI:116567947507"} for _, m in out))
        self.assertEqual(self.hub.set_wifi(self.p["KENJI"], {"t": "wifi", "pid": 0x23FDB8F3, "gc": GAMECODE}), [])  # (said again)
        self.assertTrue(any("1165-6794-7507" in line["text"] for line in self.hub.rooms["RACE1"].log))

    def test_a_game_gets_the_others_codes_but_its_own(self):
        self.hub.set_wifi(self.p["SACHA"], {"t": "wifi", "pid": 1000, "gc": GAMECODE})
        self.hub.set_wifi(self.p["OLGA"], {"t": "wifi", "pid": 1001, "gc": GAMECODE})
        out = dict(self.hub.pal_pads("RACE1", self.p["SACHA"]))
        self.assertEqual(list(out), [self.p["SACHA"].id])
        self.assertEqual(out[self.p["SACHA"].id]["friends"], "OLGA:%d" % palpad.friend_key(1001, GAMECODE))

    def test_a_game_that_comes_later_gets_the_codes_said_before(self):
        self.hub.set_wifi(self.p["KENJI"], {"t": "wifi", "pid": 0x23FDB8F3, "gc": GAMECODE})
        self.hub.leave(self.p["KENJI"])
        lena = self.hub.join("RACE1", "LENA", "IRDO")[0]
        lena.caps = {"palpad"}
        self.assertEqual(self.hub.pal_pads("RACE1", lena), [(lena.id, {"t": "palpad", "friends": "KENJI:116567947507"})])

    def test_bad_profiles_are_refused(self):
        with self.assertRaisesRegex(relay.ProtocolError, "bad wifi"):
            self.hub.set_wifi(self.p["SACHA"], {"t": "wifi", "pid": -3, "gc": GAMECODE})

    def test_names_fit_the_pal_pad(self):
        self.assertEqual(palpad.listing([("Élodie:la|grande", 5)], relay.overlay_text), "ELODIEL:5")


if __name__ == "__main__":
    unittest.main()
