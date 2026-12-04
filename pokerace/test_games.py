"""Tests for the pairs of versions that race together: python -m unittest discover pokerace"""
import json
import unittest

import effects as fx
import games
import rules
import server as relay


class GamesTest(unittest.TestCase):
    def test_the_versions_of_a_pair_race_together(self):
        hub = relay.Hub()
        hub.join("RACE1", "SACHA", "IPKE")            # HeartGold...
        hub.join("RACE1", "OLGA", "IPGE")             # ...with SoulSilver
        hub.join("UNYS", "IRIS", "IRBO")              # Black with White
        hub.join("UNYS", "TCHEN", "IRAO")
        hub.join("UNYS2", "MELIS", "IREO")            # Black 2 with White 2
        hub.join("UNYS2", "NATE", "IRDF")             # (French White 2)
        with self.assertRaisesRegex(relay.ProtocolError, "plays IPKE"):
            hub.join("RACE1", "PIERRE", "CPUE")       # Platinum is a pair of its own
        with self.assertRaisesRegex(relay.ProtocolError, "plays IRBO"):
            hub.join("UNYS", "PIERRE", "IREO")        # Black 2 is not Black
        room = hub.snapshot()["rooms"][0]
        self.assertEqual(room["family"], "IPK")
        self.assertEqual(hub.snapshot()["games"]["versions"]["IPG"], {"family": "IPK", "name": "Argent SoulSilver"})

    def test_heartgold_and_soulsilver_race_to_red_through_kanto(self):
        self.assertEqual(games.badges("IPGE"), 16)
        self.assertEqual(games.badges("CPUE"), 8)
        self.assertEqual(games.family("IPKE").regions, ("Johto", "Kanto"))
        self.assertEqual(relay.check_state({"badges": 16}), {"badges": 16})
        # (The prizes' tier out of the pair's badges: 8 of HeartGold's 16 are 4 of Platinum's.)
        self.assertEqual(fx.tier(8, 16), fx.tier(4, 8))
        self.assertEqual(fx.tier(16, 16), fx.tier(8, 8))

    def test_the_fifth_generation_s_species_come_through(self):
        self.assertEqual(relay.check_encounter({"pid": 1, "species": 649, "map": 3, "shiny": 0, "roamer": 0, "balls": 1})["species"], 649)
        # (And a Black 2 hack's later ones, by their national numbers, with their French names.)
        self.assertEqual(relay.check_encounter({"pid": 1, "species": 1025, "map": 3, "shiny": 0, "roamer": 0, "balls": 1})["species"], 1025)
        self.assertEqual(rules.species_name(830), "Blancoton")
        with self.assertRaises(relay.ProtocolError):
            relay.check_encounter({"pid": 1, "species": 1026, "map": 3, "shiny": 0, "roamer": 0, "balls": 1})

    def test_each_pair_has_its_own_static_clause_and_zones(self):
        self.assertIn(442, games.fixed("CPUE"))       # Spiritomb, in Platinum
        self.assertNotIn(442, games.fixed("IPGE"))
        self.assertIn(185, games.fixed("IPKE"))       # Sudowoodo, in HeartGold and SoulSilver
        self.assertIn(646, games.fixed("IRDO"))       # Kyurem, a legendary anywhere
        self.assertEqual(rules.zone(7, None), "carte 7")  # (a pair with no maps' table yet: a map, a zone)
        # (HeartGold and SoulSilver's zones in French, from their table: Dark Cave's two sides one zone.)
        names = json.loads((rules.WEB_DIR / "hgss_maps.json").read_text(encoding="utf-8"))["names"]
        zone = lambda name: rules.zone_name(rules.zone(names.index(name), "hgss_maps.json"))
        self.assertEqual(zone("New Bark Town"), "Bourg Geon")
        self.assertEqual(zone("Dark Cave Route 45 Side"), zone("Dark Cave Route 31 Side"))
        self.assertEqual(zone("Dark Cave Route 31 Side"), "Antre Noir")
        self.assertEqual(zone("Mount Mortar 1F Entrance"), "Mont Creuset")
        self.assertEqual(zone("Route 29"), "Route 29")
        # (Black 2 and White 2's, from theirs: a house of Aspertia City is the town's zone; Route 21 is at sea.)
        names = json.loads((rules.WEB_DIR / "bw2_maps.json").read_text(encoding="utf-8"))["names"]
        zone = lambda name: rules.zone_name(rules.zone(names.index(name), "bw2_maps.json"))
        self.assertEqual(zone("Aspertia City Inside"), "Pavonnay")
        self.assertEqual(zone("Route 21"), "Chenal 21")
        self.assertEqual(zone("Floccesy Ranch"), "Ranch d'Amaillide")

    def test_the_pages_offer_only_what_the_room_s_games_can_do(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        can = lambda: hub.snapshot()["rooms"][0]["can"]
        self.assertTrue(all(can().values()))                        # (Platinum of before: everything)
        b, _ = hub.join("RACE1", "OLGA", "CPUF")
        b.has = relay.check_has({"has": ["peers", "badges", "map", "unknown"]})
        self.assertEqual(b.has, {"peers", "badges", "map"})
        self.assertEqual((can()["visibility"], can()["tiles"], can()["modes"], can()["duels"]), (True, True, False, False))
        self.assertIn("party", hub.snapshot()["rooms"][0]["players"][1]["lacks"])
        self.assertIn("steal", hub.snapshot()["rooms"][0]["players"][1]["cant"])   # (no money to steal from it)
        self.assertNotIn("steal", hub.snapshot()["rooms"][0]["cant"])              # (Platinum's can)
        self.assertEqual(hub._odds(hub.rooms["RACE1"], b)[[fx.effect(i, None)["kind"] for i in range(len(fx.SLOTS))].index("steal")], 0)
        hub.join("OTHER", "IRIS", "ZZZE")                          # (a game no build knows...)
        other = next(r for r in hub.snapshot()["rooms"] if r["code"] == "OTHER")
        self.assertFalse(any(other["can"].values()))
        hub.join("UNYS", "TCHEN", "IRBO")                          # (Black and White: everything, duels too)
        unys = next(r for r in hub.snapshot()["rooms"] if r["code"] == "UNYS")
        self.assertEqual((unys["can"]["map"], unys["can"]["duels"], unys["can"]["modes"], unys["can"]["lean"]), (True, True, True, True))
        with self.assertRaises(relay.ProtocolError):
            relay.check_has({"has": "peers"})
        self.assertIsNone(relay.check_has({"kinds": []}))          # (a game of before)
        # A Black 2 hack's later Pokemon (its caps' "species"): the eggs' and legends' pool goes up to them.
        self.assertEqual(relay.check_species({"species": 1025}), 1025)
        self.assertIsNone(relay.check_species({}))
        for bad in (0, 1026, "1025", True):
            with self.assertRaises(relay.ProtocolError):
                relay.check_species({"species": bad})
        self.assertEqual((relay.games.top_species("IREO"), relay.games.top_species("IREO", 1025)), (649, 1025))

    def test_a_room_made_before_any_game_offers_everything(self):
        hub = relay.Hub()
        hub.set_rules("PRE", {**relay.rules_mod.DEFAULT, "mode": "nuzlocke"})   # (the organiser's page, first)
        room = hub.snapshot()["rooms"][0]
        self.assertIsNone(room["family"])
        self.assertTrue(all(room["can"].values()))
        self.assertEqual(room["rules"]["mode"], "nuzlocke")

    def test_what_a_game_of_before_lacks_is_its_pair_s(self):
        hub = relay.Hub()
        hub.join("RACE1", "SACHA", "CPUE")                                         # (no "has": Platinum's build)
        b, _ = hub.join("RACE1", "OLGA", "CPUF")
        b.has = {"peers"}
        players = hub.snapshot()["rooms"][0]["players"]
        self.assertEqual(players[0]["lacks"], sorted(games.BINGO))  # (the bingo's: a recent game's only)
        self.assertIn("badges", players[1]["lacks"])

    def test_no_badge_mission_for_a_game_that_does_not_say_its_badges(self):
        hub = relay.Hub()
        for name in ("SACHA", "OLGA"):
            hub.join("JOHTO", name, "IPGE")
        hub.race_action("JOHTO", "start")
        kinds = [m["kind"] for m in hub.rooms["JOHTO"].plays.missions.values()]
        self.assertNotIn("badge", kinds)

    def test_event_tiles_prizes_follow_the_pair_s_badges(self):
        rng = lambda: __import__("random").Random(3)
        self.assertEqual(fx.surprise(rng(), None, 8, out_of=16)["label"], fx.surprise(rng(), None, 4)["label"])

    def test_a_game_not_listed_is_a_pair_of_its_own(self):
        self.assertEqual(games.family_key("ADAE"), "ADA")
        self.assertTrue(games.same("ADAE", "ADAF"))
        self.assertIsNone(games.family("ADAE"))
        self.assertEqual(games.badges("ADAE"), games.DEFAULT_BADGES)


if __name__ == "__main__":
    unittest.main()
