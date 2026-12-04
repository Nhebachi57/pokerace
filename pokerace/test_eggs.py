"""Tests for the eggs (eggs.py): python -m unittest discover pokerace"""
import json
import random
import unittest

import eggs
import effects as fx
import rules
import server as relay
import underway

SOUL = {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI"]},
        "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0}
EGG = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "egg")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class EggsTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(4), minutes=60)
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI")}
        self.room = self.hub.rooms["RACE1"]
        self.hub.set_rules("RACE1", SOUL)
        for i, p in enumerate(self.p.values()):
            p.caps = set(fx.GAME_KINDS) | {"givemon"}
            self.hub.update(p, {"mx": 0, "map": 3, "x": 100, "z": 100, "badges": 1})
            self.party(p.name, [390 + i, 30, 20, 20, 0, 0, 100 + i, 10], [396, 41 - i, 20, 20, 0, 0, 200 + i, 10])
        self.hub.race_action("RACE1", "start")

    def to(self, out, name):
        return [m for pid, m in out if pid == self.p[name].id and m["t"] == "effect"]

    def walk(self, name, steps):
        """The player's steps east, a tile at a time; what was sent."""
        p, out = self.p[name], []
        for _ in range(steps):
            out += self.hub.update(p, {"x": p.state["x"] + 1})
        return out

    def party(self, name, *mons):
        self.hub.set_party(self.p[name], {"t": "party", "mons": [list(m) for m in mons]})

    def test_an_egg_hatches_once_walked_and_soul_links_with_the_teammates(self):
        out = self.hub.give("RACE1", "SACHA", EGG)[1]
        mine, theirs = self.room.plays.eggs["SACHA"], self.room.plays.eggs["OLGA"]
        rarity, species, pair = mine[0]["rarity"], mine[0]["species"], mine[0]["pair"]
        steps, theirs_species = eggs.RARITIES[rarity][2], theirs[0]["species"]
        self.assertEqual((len(mine), len(theirs), theirs[0]["rarity"], theirs[0]["pair"]), (1, 1, rarity, pair))
        self.assertNotIn("KENJI", self.room.plays.eggs)  # (a rival: no egg)
        for name in ("SACHA", "OLGA"):
            self.assertEqual([m["hud"] for m in self.to(out, name)], ["BONUS : OEUF " + eggs.RARITIES[rarity][1]])
        self.assertIn(species, eggs.POOLS[rarity])
        # The steps, while the episode runs: none paused, none for a warp's jump.
        self.hub.race_action("RACE1", "pause")
        self.walk("SACHA", 5)
        self.hub.race_action("RACE1", "start")
        self.hub.update(self.p["SACHA"], {"x": self.p["SACHA"].state["x"] + 40})
        self.assertEqual(mine[0]["left"], steps)
        public = self.hub.snapshot()["rooms"][0]["plays"]["eggs"]["SACHA"]
        self.assertEqual(public, [{"rarity": eggs.RARITIES[rarity][0], "left": steps, "total": steps, "species": None}])
        self.assertIn("b:OEUF %s : ECLOT DANS %d PAS" % (eggs.RARITIES[rarity][1], steps), underway.rows(self.room, "SACHA"))
        self.assertFalse([m for m in self.to(self.walk("SACHA", steps - 1), "SACHA") if m["kind"] == "givemon"])
        given = [m for m in self.to(self.walk("SACHA", 1), "SACHA") if m["kind"] == "givemon"]
        self.assertEqual([(m["species"], m["level"]) for m in given], [(species, 41)])  # (the best Pokemon's level)
        self.assertEqual(self.room.plays.eggs["SACHA"], [])
        # In the game: no catch, its own link, knocked out till the teammate's comes out of theirs.
        self.party("SACHA", [390, 30, 20, 20, 0, 0, 100, 10], [396, 41, 20, 20, 0, 0, 200, 10], [species, 41, 20, 20, 0, 0, 300, 10])
        self.assertEqual(self.room.tracker.mons["SACHA"][300].gift, pair)
        self.assertTrue(self.room.tracker.mons["SACHA"][300].waiting)
        self.assertTrue(any("attend le Pokémon de l'œuf de son coéquipier" in line["text"] for line in self.room.log))
        given = [m for m in self.to(self.walk("OLGA", steps), "OLGA") if m["kind"] == "givemon"]
        self.assertEqual([(m["species"], m["level"]) for m in given], [(theirs_species, 40)])
        self.party("OLGA", [391, 30, 20, 20, 0, 0, 101, 10], [396, 40, 20, 20, 0, 0, 201, 10], [theirs_species, 40, 20, 20, 0, 0, 301, 77])
        self.assertEqual(self.room.tracker.link(self.room.rules, "OLGA", 301), ("SACHA", 300))

    def test_both_games_say_whose_egg_it_goes_with(self):
        out = self.hub.give("RACE1", "SACHA", EGG)[1]
        steps = eggs.RARITIES[self.room.plays.eggs["SACHA"][0]["rarity"]][2]
        mine, theirs = self.room.plays.eggs["SACHA"][0]["species"], self.room.plays.eggs["OLGA"][0]["species"]
        self.assertTrue(self.to(out, "SACHA")[0]["hint"].endswith(", LIE A L OEUF DE OLGA"))
        self.assertTrue(self.to(out, "OLGA")[0]["hint"].endswith(", LIE A L OEUF DE SACHA"))
        given = [m for m in self.to(self.walk("SACHA", steps), "SACHA") if m["kind"] == "givemon"]
        self.assertEqual(given[0]["hint"], "LIE A L OEUF DE OLGA, PAS ENCORE ECLOS")
        out = self.walk("OLGA", steps)
        given = [m for m in self.to(out, "OLGA") if m["kind"] == "givemon"]
        self.assertEqual(given[0]["hint"], relay.overlay_text("LIE AU %s DE SACHA" % rules.species_name(mine)))
        told = [(m["hud"], m["hint"]) for m in self.to(out, "SACHA") if m["kind"] == "note"]
        self.assertEqual(told, [("SOUL-LINK : OEUFS LIES",
                                 relay.overlay_text("%s DE OLGA, LIE A TON %s" % (rules.species_name(theirs), rules.species_name(mine))))])

    def hatch_both(self):
        """One wheel's egg for SACHA and OLGA's paired one, both walked and seen in their parties."""
        self.hub.give("RACE1", "SACHA", EGG)
        steps = eggs.RARITIES[self.room.plays.eggs["SACHA"][0]["rarity"]][2]
        mine, theirs = self.room.plays.eggs["SACHA"][0]["species"], self.room.plays.eggs["OLGA"][0]["species"]
        self.walk("SACHA", steps)
        self.party("SACHA", [390, 30, 20, 20, 0, 0, 100, 10], [396, 41, 20, 20, 0, 0, 200, 10], [mine, 41, 20, 20, 0, 0, 300, 10])
        self.walk("OLGA", steps)
        self.party("OLGA", [391, 30, 20, 20, 0, 0, 101, 10], [396, 40, 20, 20, 0, 0, 201, 10], [theirs, 40, 20, 20, 0, 0, 301, 77])
        self.party("SACHA", [390, 30, 20, 20, 0, 0, 100, 10], [396, 41, 20, 20, 0, 0, 200, 10], [mine, 41, 20, 20, 0, 0, 300, 10])
        return mine, theirs

    def test_a_doubled_egg_gives_two_pairs_each_linked_to_its_own(self):
        self.hub._lay_eggs(self.room, self.p["SACHA"], {"tier": 1, "count": 2})
        mine, theirs = self.room.plays.eggs["SACHA"], self.room.plays.eggs["OLGA"]
        self.assertEqual((len(mine), len(theirs)), (2, 2))
        self.assertNotEqual(mine[0]["pair"], mine[1]["pair"])
        self.assertEqual([(e["pair"], e["rarity"]) for e in mine], [(e["pair"], e["rarity"]) for e in theirs])
        # Both walked at once: both hatch in the same step, each its own givemon.
        for e in mine:
            e["left"] = 1
        given = [m for m in self.to(self.walk("SACHA", 1), "SACHA") if m["kind"] == "givemon"]
        self.assertEqual(len(given), 2)
        self.assertEqual(sorted(g[1] for g in self.room.tracker.gifts["SACHA"]), sorted(e["pair"] for e in theirs))

    def test_eggs_and_their_steps_are_kept_through_a_relay_restart(self):
        self.hub.give("RACE1", "SACHA", EGG)
        self.walk("SACHA", 7)
        before = [dict(e) for e in self.room.plays.eggs["SACHA"]]
        again = relay.Hub()
        self.assertEqual(again.restore(json.loads(json.dumps(self.hub.saved()))), [])
        room = again.rooms["RACE1"]
        self.assertEqual(room.plays.eggs["SACHA"], before)
        self.assertEqual(room.plays.eggs["SACHA"][0]["left"], eggs.RARITIES[before[0]["rarity"]][2] - 7)
        self.assertEqual(room.plays.eggs["OLGA"][0]["pair"], before[0]["pair"])

    def test_a_hatched_egg_given_but_unseen_is_kept_through_a_restart(self):
        self.hub.give("RACE1", "SACHA", EGG)
        self.room.plays.eggs["SACHA"][0]["left"] = 1
        self.walk("SACHA", 1)
        again = relay.Hub()
        again.restore(json.loads(json.dumps(self.hub.saved())))
        self.assertEqual(again.rooms["RACE1"].tracker.gifts["SACHA"], self.room.tracker.gifts["SACHA"])

    def test_the_two_linked_egg_pokemon_die_together(self):
        self.hatch_both()
        t = self.room.tracker
        self.assertFalse(t.mons["SACHA"][300].waiting or t.mons["OLGA"][301].waiting)
        self.party("OLGA", [391, 30, 20, 20, 0, 0, 101, 10], [396, 40, 20, 20, 0, 0, 201, 10], [t.mons["OLGA"][301].species, 40, 0, 20, 0, 0, 301, 77])
        self.assertTrue(t.mons["OLGA"][301].dead)
        self.assertTrue(t.mons["SACHA"][300].dead)
        self.assertFalse(t.mons["SACHA"][100].dead or t.mons["OLGA"][101].dead)  # (only the egg's pair)

    def test_an_egg_pokemon_is_not_a_zones_encounter_in_a_nuzlocke(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "mode": "nuzlocke", "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        self.hub._new_egg(self.room, "SACHA", 0, 16)
        self.room.plays.eggs["SACHA"][0]["left"] = 1
        given = [m for m in self.to(self.walk("SACHA", 1), "SACHA") if m["kind"] == "givemon"]
        self.assertEqual([(m["species"], m["level"]) for m in given], [(16, 41)])
        # Hatched in zone 10, whose encounter is done (the Pokemon 390): usable, not knocked out.
        self.party("SACHA", [390, 30, 20, 20, 0, 0, 100, 10], [396, 41, 20, 20, 0, 0, 200, 10], [16, 41, 20, 20, 0, 0, 300, 10])
        mon = self.room.tracker.mons["SACHA"][300]
        self.assertFalse(mon.dead or mon.waiting or mon.void)
        self.assertFalse(any(m["kind"] in ("faint", "knock") for m in self.to(self.walk("SACHA", 1), "SACHA")))

    def test_a_full_party_keeps_the_ready_egg_on_the_relay_till_a_slot_is_free(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        six = [[16 + i, 30, 20, 20, 0, 0, 500 + i, 10] for i in range(6)]
        self.party("KENJI", *six)
        self.hub._new_egg(self.room, "KENJI", 2, 4)
        self.room.plays.eggs["KENJI"][0]["left"] = 1
        out = self.to(self.walk("KENJI", 3), "KENJI")
        self.assertFalse([m for m in out if m["kind"] == "givemon"])
        self.assertEqual([m["hud"] for m in out if m["kind"] == "note"], ["OEUF RARE PRET : EQUIPE PLEINE"])  # (once)
        self.assertIn("b:OEUF RARE : EQUIPE PLEINE", underway.rows(self.room, "KENJI"))
        again = relay.Hub()
        again.restore(json.loads(json.dumps(self.hub.saved())))
        self.assertEqual(len(again.rooms["RACE1"].plays.eggs["KENJI"]), 1)  # (kept: not in the game's memory alone)
        self.party("KENJI", *six[:5])
        given = [m for m in self.to(self.walk("KENJI", 1), "KENJI") if m["kind"] == "givemon"]
        self.assertEqual([(m["species"], m["level"]) for m in given], [(4, 30)])
        self.assertEqual(self.room.plays.eggs["KENJI"], [])

    def test_an_egg_hatches_at_level_5_with_an_empty_party(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        self.hub.set_party(self.p["KENJI"], {"t": "party", "mons": []})
        self.hub._new_egg(self.room, "KENJI", 0, 16)
        self.room.plays.eggs["KENJI"][0]["left"] = 1
        given = [m for m in self.to(self.walk("KENJI", 1), "KENJI") if m["kind"] == "givemon"]
        self.assertEqual([(m["species"], m["level"]) for m in given], [(16, 5)])

    def test_an_eggs_rarity_rises_with_the_tier(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        sacha = self.p["SACHA"]
        self.hub._lay_eggs(self.room, sacha, {"tier": 0, "count": 60})
        low = {e["rarity"] for e in self.room.plays.eggs["SACHA"]}
        self.room.plays.eggs.clear()
        self.hub._lay_eggs(self.room, sacha, {"tier": 4, "count": 60})
        high = self.room.plays.eggs["SACHA"]
        self.assertNotIn(3, low)  # (no épique at the first tier)
        self.assertIn(3, {e["rarity"] for e in high})
        self.assertNotIn(eggs.LEGENDARY, low | {e["rarity"] for e in high})  # (the streak's only)
        self.assertTrue(all(e["species"] <= 493 for e in high))  # (Platinum's Pokedex)
        self.assertNotIn("OLGA", self.room.plays.eggs)  # (no Soul-Link: no teammate's)

    def test_no_egg_for_a_game_that_cannot_give_a_pokemon(self):
        sacha = self.p["SACHA"]
        self.assertNotIn("egg", self.hub._never(sacha))
        sacha.caps = set(fx.GAME_KINDS)
        self.assertIn("egg", self.hub._never(sacha))
        # One laid before stays ready, till a game that can give it.
        self.hub._new_egg(self.room, "SACHA", 0, 16)
        self.room.plays.eggs["SACHA"][0]["left"] = 0
        self.assertEqual(self.hub._hatch(self.room, sacha), [])
        self.assertEqual(len(self.room.plays.eggs["SACHA"]), 1)


if __name__ == "__main__":
    unittest.main()
