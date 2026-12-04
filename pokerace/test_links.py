"""Tests for the Soul-Link's pairs on the player page: python -m unittest discover pokerace"""
import unittest

import rules
import server as relay
from test_effects import Clock

SOUL_LINK = {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": []}}


def mon(species, hp, pid, met):
    return [species, 5, hp, 20, 0, 0, pid, met]


class PairsTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub()
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA")}
        self.hub.set_rules("RACE1", SOUL_LINK)

    def links(self):
        return self.hub.snapshot()["rooms"][0]["links"]["A"]

    def test_a_zones_first_encounters_are_linked_whatever_came_out_of_a_box(self):
        # (A used save: Pokemon of before the race, met on the same routes long ago, come out of its
        # boxes before the race's catches there.)
        tracker = self.hub.rooms["RACE1"].tracker
        start = {"SACHA": [mon(390, 20, 1, 16)], "OLGA": [mon(393, 20, 11, 16)]}
        for name, party in start.items():
            self.hub.set_party(self.p[name], {"t": "party", "mons": party})
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": start["SACHA"] + [mon(505, 30, 2, 124), mon(510, 30, 3, 124)]})
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": start["OLGA"] + [mon(521, 30, 16, 125)]})
        for name, pid, zone in (("SACHA", 4, "Route 19"), ("OLGA", 14, "Route 19"), ("SACHA", 5, "Route 20"), ("OLGA", 15, "Route 20")):
            tracker.encounter(name, zone, pid, 509, False, False, True)
        # (Both catch their Route 19 one; on Route 20 only SACHA, OLGA's fled.)
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": start["SACHA"] + [mon(509, 20, 4, 124), mon(504, 20, 5, 125)]})
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": start["OLGA"] + [mon(509, 20, 14, 124)]})
        pairs = {(p["a"] and p["a"]["pid"], p["b"] and p["b"]["pid"]) for p in self.links()}
        self.assertEqual(pairs, {(1, 11), (2, None), (3, None), (4, 14), (5, None), (None, 16)})

    def test_a_new_race_knocks_out_what_was_there_before_it(self):
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [mon(390, 20, 1, 16)]})
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [mon(390, 20, 1, 16), mon(509, 20, 2, 124)]})
        _, out = self.hub.race_action("RACE1", "reset")  # (the organiser's new race, SACHA's Chacripan kept)
        ko = [(m["pid"], m["hud"]) for _, m in out if m.get("kind") == "ko"]
        self.assertEqual(ko, [(2, "NUZLOCKE : D AVANT LA COURSE")])
        self.assertEqual([p["a"]["pid"] for p in self.links()], [1])  # (out of the pairs: no link)

    def test_linked_waiting_and_dead_for_good(self):
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [mon(390, 20, 1, 16)]})
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [mon(390, 20, 1, 16), mon(396, 20, 2, 18)]})
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(393, 20, 11, 16)]})
        pairs = self.links()
        self.assertEqual([(p["a"]["species"], p["b"] and p["b"]["species"]) for p in pairs], [(390, 393), (396, None)])
        self.assertEqual((pairs[0]["a"]["pid"], pairs[0]["b"]["pid"]), (1, 11))  # (the page finds them in the teams)
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(393, 0, 11, 16)]})   # Tiplouf falls...
        pairs = self.links()
        self.assertTrue(pairs[0]["b"]["dead"])
        self.assertTrue(pairs[0]["a"]["dead"])                                           # ...and takes Ouisticram
        self.assertEqual(pairs[0]["a"]["name"], rules.species_name(390))

    def test_the_teammates_not_linked_yet_come_last(self):
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(393, 20, 11, 16)]})
        self.assertEqual([(p["a"], p["b"]["species"]) for p in self.links()], [(None, 393)])

    def test_no_pairs_outside_soul_link(self):
        self.hub.set_rules("RACE1", {**SOUL_LINK, "mode": "nuzlocke"})
        self.assertEqual(self.hub.snapshot()["rooms"][0]["links"], {})


class UnpairedTest(unittest.TestCase):
    """A Pokemon in a party whose linked one, caught and alive, stays out of the teammate's party (in
    a box): both told after a minute of the episode, with what to do."""

    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock)
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA")}
        self.hub.set_rules("RACE1", {**SOUL_LINK, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        # (Route 1: SACHA's Ouisticram with OLGA's Tiplouf; Route 2: SACHA's Etourmi, OLGA's Lixy.)
        self.party("SACHA", mon(390, 20, 1, 16), mon(396, 20, 2, 18))
        self.party("OLGA", mon(393, 20, 11, 16), mon(403, 20, 12, 18))
        self.hub.race_action("RACE1", "start")

    def party(self, name, *mons):
        """A party sent, and the relay's next tick (every quarter of a second) seeing it."""
        self.hub.set_party(self.p[name], {"t": "party", "mons": list(mons)})
        self.hub.tick()

    def told(self, seconds):
        """What the next tick, `seconds` later, tells the games about split pairs."""
        self.clock.now += seconds
        names = {p.id: p.name for p in self.p.values()}
        return [(names[to], m["hud"], m["hint"]) for to, m in self.hub.tick()
                if m["t"] == "effect" and "RANGE" in m.get("hint", "")]

    def test_both_told_after_a_minute_once(self):
        self.party("OLGA", mon(403, 20, 12, 18))                       # Tiplouf to the PC
        self.assertEqual(self.told(relay.UNPAIRED_SECONDS - 1), [])   # (a minute to put it right)
        said = self.told(1)
        name = lambda species: relay.overlay_text(rules.species_name(species))
        self.assertEqual(said, [
            ("SACHA", "SOUL-LINK : %s DE OLGA N EST PAS DANS SON EQUIPE" % name(393), "OLGA DOIT LE PRENDRE AU PC, OU RANGE TON " + name(390)),
            ("OLGA", "SOUL-LINK : TON %s EST AU PC" % name(393),
             "%s DE SACHA EST DANS SON EQUIPE : PRENDS-LE, OU SACHA LE RANGE" % name(390))])
        self.assertEqual(self.hub.snapshot()["rooms"][0]["unpaired"],
                         [{"player": "SACHA", "pid": 1, "species": 390, "mate": "OLGA", "mate_pid": 11, "mate_species": 393}])
        self.assertEqual(self.told(600), [])                           # (once)
        self.party("OLGA", mon(393, 20, 11, 16), mon(403, 20, 12, 18))  # put right: the page's line goes
        self.told(1)
        self.assertEqual(self.hub.snapshot()["rooms"][0]["unpaired"], [])

    def test_not_while_paused_and_not_when_put_right_in_time(self):
        self.party("OLGA", mon(403, 20, 12, 18))
        self.hub.race_action("RACE1", "pause")
        self.assertEqual(self.told(600), [])                           # (the minute is the episode's)
        self.hub.race_action("RACE1", "start")
        self.told(30)
        self.party("SACHA", mon(396, 20, 2, 18))                       # Ouisticram to the PC too
        self.assertEqual(self.told(60), [])

    def test_not_caught_yet_dead_or_both_in_boxes(self):
        self.party("SACHA", mon(390, 20, 1, 16), mon(396, 20, 2, 18), mon(399, 20, 3, 20))  # (Keunotor: no link yet)
        self.party("OLGA", mon(393, 20, 11, 16), mon(403, 0, 12, 18))  # Lixy dies, Etourmi with it: the pair is lost
        self.party("OLGA", mon(393, 20, 11, 16))                       # (Lixy to the PC, Etourmi still out: dead)
        self.assertEqual(self.told(relay.UNPAIRED_SECONDS * 2), [])
        self.party("SACHA", mon(399, 20, 3, 20))                       # both of Route 1's in the PC
        self.party("OLGA", mon(403, 0, 12, 18))
        self.assertEqual(self.told(relay.UNPAIRED_SECONDS * 2), [])


if __name__ == "__main__":
    unittest.main()
