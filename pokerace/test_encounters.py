"""Tests for the Nuzlocke's first-encounter rule: python -m unittest discover pokerace"""
import json
import random
import unittest

import effects as fx
import games
import rules
import server as relay
from test_effects import Clock, slot

NAMES = json.loads((rules.WEB_DIR / "platinum_maps.json").read_text(encoding="utf-8"))["names"]
NUZLOCKE = {**rules.DEFAULT, "mode": "nuzlocke"}


def header(name):
    return NAMES.index(name)


def mon(species, hp, pid, met=16):
    return [species, 5, hp, 20, 0, 0, pid, met]


class ZoneTest(unittest.TestCase):
    def test_a_zone_is_a_place_without_its_floors_rooms_or_halves(self):
        for name, zone in (("Route 204 South", "Route 204"), ("Route 204 North", "Route 204"), ("Route 201", "Route 201"),
                           ("Mt Coronet 1F South", "Mt Coronet"), ("Mt Coronet Outside North", "Mt Coronet"),
                           ("Great Marsh 3", "Great Marsh"), ("Iron Island B1F Left Room", "Iron Island"),
                           ("Lake Verity Low Water", "Lake Verity"), ("Turnback Cave Pillar 1 Room 1", "Turnback Cave")):
            self.assertEqual(rules.zone(header(name), "platinum_maps.json"), zone, name)
        self.assertEqual(rules.zone_name("Mt Coronet"), "Mont Couronné")

    def test_a_given_one_counts_in_its_town_for_a_building(self):
        self.assertEqual(rules.town_zone(header("Hearthome City Mart"), "platinum_maps.json"), "Hearthome City")
        self.assertEqual(rules.town_zone(header("Route 204 North"), "platinum_maps.json"), "Route 204")
        hgss = json.loads((rules.WEB_DIR / "hgss_maps.json").read_text(encoding="utf-8"))["names"]
        self.assertEqual(rules.town_zone(hgss.index("Goldenrod City Bills House"), "hgss_maps.json"), "Goldenrod City")
        self.assertEqual(rules.town_zone(hgss.index("Dragons Den Shrine"), "hgss_maps.json"), "Dragons Den")


class TrackerEncounterTest(unittest.TestCase):
    def setUp(self):
        self.t = rules.Tracker()

    def meet(self, pid, zone="Route 202", species=399, shiny=False, roamer=False, balls=True, rolled=False):
        return self.t.encounter("SACHA", zone, pid, species, shiny, roamer, balls, games.fixed("CPUE"), rolled=rolled)

    def test_a_legend_the_grass_rolled_is_no_static_one(self):
        self.assertEqual(self.meet(2, species=487, rolled=True), "first")   # (a randomised ROM's Giratina in the grass)
        self.assertEqual(self.meet(3, species=487, rolled=True), "again")
        self.assertEqual(self.meet(4, species=487), "fixed")                # (one a script made: the static clause)

    def test_only_the_zones_first_encounter_may_be_caught(self):
        self.assertEqual(self.meet(1, balls=False), "")       # no Poké Ball yet: it does not count
        self.assertEqual(self.meet(2), "first")
        self.assertEqual(self.meet(2), "first")               # (the same one, met again)
        self.assertEqual(self.meet(3), "again")
        self.assertEqual(self.meet(4, zone="Route 203"), "first")

    def test_the_shiny_and_static_clauses(self):
        self.meet(2)
        self.assertEqual(self.meet(3, shiny=True), "shiny")
        self.assertEqual(self.meet(5, species=480), "fixed")   # Uxie
        self.assertEqual(self.meet(6, species=442), "fixed")   # Spiritomb
        self.assertEqual(self.meet(7, roamer=True), "fixed")   # (Mesprit, Cresselia...)
        self.assertEqual(self.t.forbidden.get("SACHA", set()), set())

    def test_one_shiny_catch_a_zone(self):
        self.meet(2)
        self.assertEqual(self.meet(3, shiny=True), "shiny")
        self.assertEqual(self.meet(3, shiny=True), "shiny")                  # (the same one, met again)
        self.assertEqual(self.meet(4, shiny=True), "again")                  # (that zone's shiny is past)
        self.assertEqual(self.t.forbidden["SACHA"], {4})
        self.assertEqual(self.meet(5, zone="Route 203", shiny=True), "first")  # (a zone's first, a shiny: its one)
        self.assertEqual(self.meet(6, zone="Route 203", shiny=True), "again")
        self.assertEqual(self.meet(7, zone="Route 204", species=480, shiny=True), "fixed")  # (the static clause stays)

    def test_a_forbidden_catch_is_knocked_out_and_no_death(self):
        self.meet(2)
        self.meet(3)                                          # (the Great Marsh's Safari Balls...)
        notes, knock = self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1), mon(399, 15, 3)])
        self.assertEqual(knock, [("SACHA", 3, "catch")])
        self.assertIn("interdite", notes[0])
        self.assertEqual(self.t.dead("SACHA"), [])
        self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1), mon(399, 0, 3)])
        notes, knock = self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1), mon(399, 20, 3)])  # healed
        self.assertEqual(knock, [("SACHA", 3, "catch")])

    def test_a_given_one_is_its_zones_catch_or_out(self):
        self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1)])                     # (the starter, alone)
        self.meet(2)
        party = [mon(390, 20, 1), mon(399, 15, 2)]
        notes, knock = self.t.update(NUZLOCKE, "SACHA", party + [mon(133, 20, 5)], "Route 202")
        self.assertEqual(knock, [("SACHA", 5, "gift")])                           # (Route 202 done: its catch made)
        self.assertIn("zone déjà faite", notes[0])
        self.assertEqual(self.t.dead("SACHA"), [])
        party.append(mon(133, 20, 5))
        notes, knock = self.t.update(NUZLOCKE, "SACHA", party + [mon(213, 20, 6)], "Hearthome City")
        self.assertEqual(knock, [])                                               # (a zone not done: it is its catch)
        self.assertIn("1re rencontre", notes[0])
        self.assertFalse(self.t.catchable("SACHA", "Hearthome City"))
        party.append(mon(213, 20, 6))
        notes, knock = self.t.update(NUZLOCKE, "SACHA", party, "Route 203")
        self.assertEqual(knock, [])                                               # (seen again elsewhere: nothing more)

    def test_a_given_shiny_has_the_shiny_clause_and_an_egg_or_a_fixed_one_no_rule(self):
        self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1)])
        self.meet(2)
        party = [mon(390, 20, 1), mon(399, 15, 2)]
        _, knock = self.t.update(NUZLOCKE, "SACHA", party + [mon(133, 20, 5) + [1]], "Route 202")
        self.assertEqual(knock, [])                                               # (its zone's shiny, none yet)
        _, knock = self.t.update(NUZLOCKE, "SACHA", party + [mon(133, 20, 5) + [1], mon(133, 20, 6) + [1]], "Route 202")
        self.assertEqual(knock, [("SACHA", 6, "gift")])                           # (that zone's shiny is past)
        egg = [175, 1, 10, 10, 0, 1, 9, 16]
        self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1), egg], "Route 202")
        _, knock = self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1), mon(175, 1, 9)], "Route 202")
        self.assertEqual(knock, [])                                               # (hatched: no gift)
        self.meet(11, species=480)                                                # (Uxie: the static clause)
        _, knock = self.t.update(NUZLOCKE, "SACHA", [mon(390, 20, 1), mon(480, 50, 11)], "Route 202")
        self.assertEqual(knock, [])

    def test_a_forbidden_catch_takes_no_teammate_down_in_soul_link(self):
        rules_ = {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": []}}
        self.t.update(rules_, "OLGA", [mon(390, 20, 10), mon(396, 20, 11)])
        self.meet(2)
        self.meet(3)
        self.t.update(rules_, "SACHA", [mon(390, 20, 1), mon(399, 15, 3)])
        notes, knock = self.t.update(rules_, "SACHA", [mon(390, 20, 1), mon(399, 0, 3)])
        self.assertEqual(knock, [])


class HubEncounterTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(rng=random.Random(3))
        self.a = self.hub.join("RACE1", "SACHA", "CPUE")[0]
        self.hub.set_rules("RACE1", NUZLOCKE)
        self.room = self.hub.rooms["RACE1"]

    def meet(self, pid, name="Route 202", **more):
        msg = {"t": "encounter", "pid": pid, "species": 399, "map": header(name), "shiny": 0, "roamer": 0, "balls": 1, **more}
        return [m for _, m in self.hub.encounter(self.a, msg)]

    def test_the_game_is_told_which_it_may_catch(self):
        first = self.meet(7)
        self.assertEqual((first[0]["kind"], first[0]["hud"]), ("note", "NUZLOCKE : 1RE RENCONTRE ICI"))
        self.assertIn("1re rencontre à Route 202", self.room.log[-1]["text"])
        again = self.meet(8)
        self.assertEqual((again[0]["kind"], again[0]["pid"]), ("nocatch", 8))
        logged = len(self.room.log)
        self.hub.effect_done(self.a, {"t": "effect_done", "id": again[0]["id"], "ok": 1, "hud": again[0]["hud"]})
        self.assertEqual(len(self.room.log), logged)              # (not in the log at each battle)

    def test_a_forbidden_catch_is_knocked_out_in_the_game(self):
        self.meet(7)
        self.meet(8)
        out = self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1), mon(399, 15, 8)]})
        self.assertEqual([(m["kind"], m["pid"], m["hud"]) for _, m in out], [("ko", 8, "NUZLOCKE : CAPTURE INTERDITE")])

    def test_one_given_in_a_zone_done_is_knocked_out_in_the_game(self):
        self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1)]})
        self.meet(7)
        self.a.state["map"] = header("Route 202")
        out = self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1), mon(399, 15, 7), mon(133, 20, 5)]})
        self.assertEqual([(m["kind"], m["pid"], m["hud"], m["hint"]) for _, m in out if m.get("kind")],
                         [("ko", 5, "NUZLOCKE : DON INTERDIT", "RECU DANS UNE ZONE DEJA FAITE")])

    def test_outside_a_nuzlocke_nothing_is_said(self):
        self.hub.set_rules("RACE1", rules.DEFAULT)
        self.assertEqual(self.meet(7), [])

    def test_a_bad_encounter_is_refused(self):
        with self.assertRaises(relay.ProtocolError):
            self.meet(7, species=0)


class SoulLinkCase(unittest.TestCase):
    """SACHA and OLGA, a Soul-Link team on Route 202."""

    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(rng=random.Random(3), clock=self.clock)
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA")}
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": []}})
        self.room = self.hub.rooms["RACE1"]
        for name, starter in (("SACHA", 1), ("OLGA", 11)):
            self.hub.set_party(self.p[name], {"t": "party", "mons": [mon(390, 20, starter)]})
            self.hub.update(self.p[name], {"map": header("Route 202"), "field": 1})

    def meet(self, name, pid, shiny=0, **more):
        msg = {"t": "encounter", "pid": pid, "species": 399, "map": header("Route 202"), "shiny": shiny, "roamer": 0, "balls": 1, **more}
        return [m for _, m in self.hub.encounter(self.p[name], msg)]

    def party(self, name, *mons):
        return [m for _, m in self.hub.set_party(self.p[name], {"t": "party", "mons": list(mons)})]

    def fight(self, name, pid, *party):
        """A player's first encounter on Route 202 and its battle, their party after it as given; what
        the relay says once the battle is over, as (to whom, effect)."""
        self.meet(name, pid)
        self.hub.update(self.p[name], {"field": 0})
        self.party(name, *party)
        self.hub.update(self.p[name], {"field": 1})
        self.clock.now += relay.strategy.REDO_WAIT + 1
        return [(to, m) for to, m in self.hub.tick() if m.get("t") == "effect"]


class MissedFirstTest(SoulLinkCase):
    """A Soul-Link zone's first encounter missed (rules.Tracker.redo_end): no pair for the teammate's there."""

    def test_the_teammates_linked_one_dies(self):
        self.assertEqual(self.fight("OLGA", 12, mon(390, 20, 11), mon(399, 15, 12)), [])
        out = self.fight("SACHA", 2, mon(390, 20, 1))
        self.assertEqual([(to, m["pid"], m["hud"], m["hint"]) for to, m in out],
                         [(self.p["OLGA"].id, 12, "SOUL-LINK : KEUNOTOR MORT", "SACHA A RATE SA CAPTURE")])
        self.assertTrue(self.room.tracker.mons["OLGA"][12].dead)
        self.assertIn("SACHA a raté sa capture", self.room.log[-1]["text"])

    def test_the_teammates_first_there_after_is_no_catch(self):
        self.assertEqual(self.fight("SACHA", 2, mon(390, 20, 1)), [])
        self.assertFalse(self.room.tracker.catchable("OLGA", "Route 202", "SACHA"))
        self.assertEqual([(m["kind"], m["hud"], m["hint"]) for m in self.meet("OLGA", 12) if m.get("kind")],
                         [("nocatch", "SOUL-LINK : PAS DE CAPTURE ICI", "SACHA A RATE LA SIENNE ICI")])
        out = self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))                   # (caught all the same: a game away)
        self.assertEqual([(m["pid"], m["hud"]) for m in out if m.get("kind") == "ko"], [(12, "SOUL-LINK : SANS PAIRE POSSIBLE")])

    def test_the_teammates_one_met_but_unseen_goes_as_it_comes(self):
        self.meet("OLGA", 12)                                                          # (its battle on, or its catch in a box)
        self.assertEqual(self.fight("SACHA", 2, mon(390, 20, 1)), [])
        out = self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))
        self.assertEqual([(m["pid"], m["hud"]) for m in out if m.get("kind") == "ko"], [(12, "SOUL-LINK : SANS PAIRE POSSIBLE")])
        self.assertIn("sa paire est ratée", self.room.log[-1]["text"])

    def test_a_catch_maybe_in_a_box_leaves_the_teammates_usable(self):
        eggs = [[175, 1, 10, 10, 0, 1, 20 + i, 16] for i in range(5)]
        self.assertEqual(self.fight("SACHA", 2, mon(390, 20, 1), *eggs), [])           # (a full party: in a box, maybe)
        self.assertEqual(self.fight("OLGA", 12, mon(390, 20, 11), mon(399, 15, 12)), [])
        self.assertFalse(self.room.tracker.mons["OLGA"][12].waiting)
        self.party("SACHA", mon(390, 20, 1), mon(399, 15, 2), *eggs[:4])                # (out of the box)
        self.assertEqual(self.room.tracker.link(self.room.rules, "OLGA", 12), ("SACHA", 2))

    def test_a_catch_is_usable_while_the_teammate_still_fights_for_theirs(self):
        self.meet("OLGA", 12)
        self.hub.update(self.p["OLGA"], {"field": 0})                                  # (her battle on, for minutes)
        self.assertEqual(self.fight("SACHA", 2, mon(390, 20, 1), mon(399, 15, 2)), [])
        self.assertFalse(self.room.tracker.mons["SACHA"][2].waiting)
        self.assertEqual([m for m in self.party("SACHA", mon(390, 20, 1), mon(399, 15, 2)) if m.get("kind") == "ko"], [])
        self.clock.now += 180
        self.hub.update(self.p["OLGA"], {"field": 0})
        self.assertEqual([m for _, m in self.hub.tick() if m.get("t") == "effect"], [])
        self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))                          # (caught at last)
        self.hub.update(self.p["OLGA"], {"field": 1})
        self.clock.now += relay.strategy.REDO_WAIT + 1
        self.assertEqual([m for _, m in self.hub.tick() if m.get("t") == "effect"], [])
        self.assertFalse(self.room.tracker.mons["SACHA"][2].dead)
        self.assertEqual(self.room.tracker.link(self.room.rules, "SACHA", 2), ("OLGA", 12))

    def test_a_legend_in_the_grass_is_the_zones_first_and_linked(self):
        huds = lambda out: [m["hud"] for m in out if m.get("kind")]
        self.fight("OLGA", 12, mon(390, 20, 11), mon(399, 15, 12))
        self.assertEqual(huds(self.meet("SACHA", 2, species=487, rolled=1)), ["NUZLOCKE : 1RE RENCONTRE ICI"])
        self.hub.update(self.p["SACHA"], {"field": 0})
        self.party("SACHA", mon(390, 20, 1), mon(487, 30, 2))
        self.hub.update(self.p["SACHA"], {"field": 1})
        self.clock.now += relay.strategy.REDO_WAIT + 1
        self.hub.tick()
        self.assertEqual(self.room.tracker.link(self.room.rules, "SACHA", 2), ("OLGA", 12))
        self.assertEqual(huds(self.meet("SACHA", 3, species=487, rolled=1)), ["NUZLOCKE : PAS DE CAPTURE ICI"])

    def test_a_battles_first_fade_is_no_battle_over(self):
        self.fight("OLGA", 12, mon(390, 20, 11), mon(399, 15, 12))
        self.meet("SACHA", 2)
        for field in (0, 1, 0):                                                         # (the field gone a frame, then the battle)
            self.hub.update(self.p["SACHA"], {"field": field})
        self.clock.now += relay.strategy.REDO_WAIT + 1
        self.assertEqual([m for _, m in self.hub.tick() if m.get("t") == "effect"], [])
        self.assertFalse(self.room.tracker.mons["OLGA"][12].dead)
        self.party("SACHA", mon(390, 20, 1), mon(399, 15, 2))
        self.hub.update(self.p["SACHA"], {"field": 1})
        self.clock.now += relay.strategy.REDO_WAIT + 1
        self.assertEqual([m for _, m in self.hub.tick() if m.get("t") == "effect"], [])
        self.assertEqual(self.room.tracker.link(self.room.rules, "OLGA", 12), ("SACHA", 2))

    def test_out_of_a_soullink_a_missed_first_is_nothing(self):
        self.hub.set_rules("RACE1", NUZLOCKE)
        self.meet("SACHA", 2)
        self.assertEqual(self.room.tracker.redo, {})


class OwedShinyTest(SoulLinkCase):
    """A Soul-Link shiny owes the teammate one in its zone (server.Hub._owe_shiny), the two linked."""

    def shiny_to(self, out, name):
        return [m for to, m in out if to == self.p[name].id and m.get("kind") == "shiny"]

    def test_a_shiny_owes_the_teammate_one_in_its_zone_once(self):
        self.p["OLGA"].caps = {"shiny", "zoneshiny"}
        self.fight("SACHA", 2, mon(390, 20, 1), mon(399, 15, 2))
        out = self.hub.encounter(self.p["SACHA"], {"t": "encounter", "pid": 3, "species": 487, "map": header("Route 202"), "shiny": 1,
                                                   "roamer": 0, "balls": 1, "rolled": 1})   # (a legend, shiny: its catch allowed)
        owed = self.shiny_to(out, "OLGA")
        self.assertEqual(len(owed), 1)
        self.assertIn(str(header("Route 202")), owed[0]["maps"].split("|"))
        self.assertEqual(owed[0]["hud"], "SOUL-LINK : SHINY ATTITRE")
        self.assertNotIn("linked", owed[0])
        self.assertEqual(self.shiny_to(out, "SACHA"), [])                               # (not the wheel's: none back)
        again = self.hub.encounter(self.p["SACHA"], {"t": "encounter", "pid": 4, "species": 399, "map": header("Route 202"), "shiny": 1,
                                                     "roamer": 0, "balls": 1})
        self.assertEqual(self.shiny_to(again, "OLGA"), [])                              # (one a zone)

    def test_the_owed_shiny_is_linked_to_the_one_that_owed_it(self):
        self.p["OLGA"].caps = {"shiny", "zoneshiny"}
        self.fight("SACHA", 2, mon(390, 20, 1), mon(399, 15, 2))
        self.meet("SACHA", 3, shiny=1)
        self.party("SACHA", mon(390, 20, 1), mon(399, 15, 2), mon(399, 15, 3))
        out = self.hub.encounter(self.p["OLGA"], {"t": "encounter", "pid": 13, "species": 399, "map": header("Route 202"), "shiny": 1,
                                                  "roamer": 0, "balls": 1})          # (her game made it shiny)
        self.assertEqual(self.shiny_to(out, "SACHA"), [])                               # (SACHA has had his: none owed back)
        self.party("OLGA", mon(390, 20, 11), mon(399, 15, 13))
        t, rules_ = self.room.tracker, self.room.rules
        self.assertEqual((t.link(rules_, "SACHA", 3), t.link(rules_, "OLGA", 13)), (("OLGA", 13), ("SACHA", 3)))

    def test_both_games_say_whose_shiny_it_is(self):
        self.p["OLGA"].caps = {"shiny", "zoneshiny"}
        self.fight("SACHA", 2, mon(390, 20, 1), mon(399, 15, 2))
        out = self.hub.encounter(self.p["SACHA"], {"t": "encounter", "pid": 3, "species": 396, "map": header("Route 202"), "shiny": 1,
                                                   "roamer": 0, "balls": 1})
        said = [m for to, m in out if to == self.p["SACHA"].id and m.get("kind") == "note"]
        self.assertEqual(said[0]["hint"], "OLGA EN AURA UN ICI, LIE AU TIEN")
        self.assertEqual(self.shiny_to(out, "OLGA")[0]["src"], relay.overlay_text(rules.species_name(396) + " DE SACHA"))
        out = self.hub.encounter(self.p["OLGA"], {"t": "encounter", "pid": 13, "species": 399, "map": header("Route 202"), "shiny": 1,
                                                  "roamer": 0, "balls": 1})          # (her game made it shiny)
        hers = [(m["hud"], m["hint"]) for to, m in out if to == self.p["OLGA"].id and m.get("kind") == "note"]
        self.assertEqual(hers, [("SOUL-LINK : TON SHINY ATTITRE", relay.overlay_text("LIE AU %s DE SACHA" % rules.species_name(396)))])
        his = [(m["hud"], m["hint"]) for to, m in out if to == self.p["SACHA"].id and m.get("kind") == "note"]
        self.assertEqual(his, [("SOUL-LINK : SHINY ATTITRE TROUVE",
                                relay.overlay_text("%s DE OLGA, LIE A TON %s" % (rules.species_name(399), rules.species_name(396))))])
        self.assertIn("trouve son chromatique attitré", self.room.log[-1]["text"])

    def test_an_owed_shiny_waits_for_a_game_away_or_started_again(self):
        self.fight("SACHA", 2, mon(390, 20, 1), mon(399, 15, 2))
        self.hub.leave(self.p["OLGA"])
        self.meet("SACHA", 3, shiny=1)
        self.assertIn("dès que son jeu revient", self.room.log[-1]["text"])
        olga = self.p["OLGA"] = self.hub.join("RACE1", "OLGA", "CPUE")[0]
        olga.caps = {"shiny", "zoneshiny"}
        again = [m for _, m in self.hub.owed_shinies(olga) if m.get("kind") == "shiny"]
        self.assertEqual(len(again), 1)
        self.assertIn(str(header("Route 202")), again[0]["maps"].split("|"))
        self.assertEqual(len(self.hub.owed_shinies(olga)), 1)                           # (each time it comes back, till met)
        self.hub.update(olga, {"map": header("Route 202"), "field": 1})
        self.meet("OLGA", 13, shiny=1)
        self.assertEqual(self.hub.owed_shinies(olga), [])

    def test_the_wheels_two_shinies_are_linked_and_owe_no_other(self):
        for p in self.p.values():
            p.caps = {"shiny", "zoneshiny"}
        self.hub.give("RACE1", "SACHA", slot("shiny"))                                  # (OLGA's next wild one shiny too)
        out = self.hub.encounter(self.p["SACHA"], {"t": "encounter", "pid": 3, "species": 396, "map": header("Route 202"), "shiny": 1,
                                                   "roamer": 0, "balls": 1})
        self.assertEqual(self.shiny_to(out, "OLGA"), [])                                # (no owed one: she has the wheel's)
        said = [m["hint"] for to, m in out if to == self.p["SACHA"].id and m.get("kind") == "note"]
        self.assertEqual(said, ["LIE AU PROCHAIN SHINY DE OLGA"])
        self.hub.update(self.p["OLGA"], {"map": header("Route 203")})
        out = self.hub.encounter(self.p["OLGA"], {"t": "encounter", "pid": 13, "species": 399, "map": header("Route 203"), "shiny": 1,
                                                  "roamer": 0, "balls": 1})          # (elsewhere: linked all the same)
        self.assertEqual(self.shiny_to(out, "SACHA"), [])
        his = [(m["hud"], m["hint"]) for to, m in out if to == self.p["SACHA"].id and m.get("kind") == "note"]
        self.assertEqual(his, [("SOUL-LINK : SHINY LIE",
                                relay.overlay_text("%s DE OLGA, LIE A TON %s" % (rules.species_name(399), rules.species_name(396))))])
        self.party("SACHA", mon(390, 20, 1), mon(396, 15, 3))
        self.party("OLGA", mon(390, 20, 11), mon(399, 15, 13))
        t, rules_ = self.room.tracker, self.room.rules
        self.assertEqual((t.link(rules_, "SACHA", 3), t.link(rules_, "OLGA", 13)), (("OLGA", 13), ("SACHA", 3)))
        out = self.hub.encounter(self.p["OLGA"], {"t": "encounter", "pid": 14, "species": 399, "map": header("Route 206"), "shiny": 1,
                                                  "roamer": 0, "balls": 1})          # (a shiny of her own, later: owes as ever)
        self.assertEqual(len(self.shiny_to(out, "SACHA")), 1)

    def test_a_game_that_cannot_is_owed_nothing(self):
        out = self.hub.encounter(self.p["SACHA"], {"t": "encounter", "pid": 3, "species": 399, "map": header("Route 202"), "shiny": 1,
                                                   "roamer": 0, "balls": 1})
        self.assertEqual(self.shiny_to(out, "OLGA"), [])
        self.assertIn("n'a pas pu être préparé", self.room.log[-1]["text"])


class BoxedCatchTest(SoulLinkCase):
    def test_one_caught_into_a_box_dies_as_it_comes_out_when_its_pair_died(self):
        self.meet("SACHA", 2)
        self.party("SACHA", mon(390, 20, 1), mon(396, 15, 2))
        self.meet("OLGA", 12)                                                          # (caught into her PC: unseen)
        self.party("SACHA", mon(390, 20, 1), mon(396, 0, 2))                            # (Étourmi dies)
        out = self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))                   # (Keunotor out of the PC)
        self.assertEqual([(m["pid"], m["hud"], m["hint"]) for m in out if m.get("kind") == "ko"],
                         [(12, "LIEN D AME : KEUNOTOR K.O.", "ETOURMI DE SACHA EST TOMBE")])
        self.assertTrue(self.room.tracker.mons["OLGA"][12].dead)
        self.assertIn("mort pendant qu'il était au PC", self.room.log[-1]["text"])


class SecondChanceTest(SoulLinkCase):
    """The wheel's Deuxième chance (strategy.py): the catch of the zone the player is in undone."""

    def use(self, **body):
        self.hub.give("RACE1", "SACHA", next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "second"))
        item = next(it for it in self.room.plays.inventory["SACHA"] if it["kind"] == "second")
        return [m for _, m in self.hub.play("RACE1", "SACHA", {"action": "use", "item": item["id"], **body})]

    def test_the_catch_dies_the_zone_opens_and_the_teammates_one_takes_the_next(self):
        self.meet("SACHA", 2)
        self.meet("OLGA", 12)
        self.party("SACHA", mon(390, 20, 1), mon(399, 15, 2))
        self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))
        self.hub.give("RACE1", "SACHA", next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "second"))
        view = self.hub.snapshot()["rooms"][0]["plays"]["second"]["SACHA"]
        self.assertEqual(view, {"zone": "Route 202", "normal": {"name": "Keunotor", "fate": "dies"}, "shiny": None})
        self.room.plays.inventory["SACHA"] = []
        out = self.use()
        self.assertEqual([(m["kind"], m["pid"], m["hud"]) for m in out if m.get("kind") == "ko"], [("ko", 2, "DEUXIEME CHANCE : KEUNOTOR K.O.")])
        self.assertIn("reste en vie", self.room.log[-1]["text"])
        self.assertEqual(self.party("SACHA", mon(390, 20, 1), mon(399, 0, 2)), [])     # (knocked out: no link falls)
        self.assertFalse(self.room.tracker.mons["OLGA"][12].dead)
        self.assertEqual(self.meet("SACHA", 3)[0]["hud"], "NUZLOCKE : 1RE RENCONTRE ICI")
        self.party("SACHA", mon(390, 20, 1), mon(399, 0, 2), mon(399, 15, 3))
        self.assertEqual(self.room.tracker.link(self.room.rules, "SACHA", 3), ("OLGA", 12))
        out = self.party("SACHA", mon(390, 20, 1), mon(399, 0, 2), mon(399, 0, 3))
        self.assertEqual([(m["kind"], m["pid"]) for _, m in self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(390, 20, 11), mon(399, 15, 12)]})
                          if m.get("kind") == "ko"], [("ko", 12)])                      # (the new pair: it falls with it)

    def test_a_missed_catch_kills_nothing_and_the_shiny_is_apart(self):
        self.meet("SACHA", 2)                                                          # (missed: not in the party)
        self.meet("SACHA", 6, shiny=1)
        self.party("SACHA", mon(390, 20, 1), mon(399, 15, 6))
        out = self.use()
        self.assertEqual([m["hud"] for m in out if m.get("kind")], ["DEUXIEME CHANCE : ZONE ROUVERTE"])
        self.assertFalse(self.room.tracker.mons["SACHA"][6].dead)                       # (its shiny stays)
        self.assertEqual(self.meet("SACHA", 7)[0]["hud"], "NUZLOCKE : 1RE RENCONTRE ICI")
        out = self.use(shiny=True)
        self.assertEqual([(m["kind"], m["pid"]) for m in out if m.get("kind") == "ko"], [("ko", 6)])
        self.assertEqual(self.meet("SACHA", 8, shiny=1)[0]["hud"], "NUZLOCKE : CHROMATIQUE, CAPTURE OK")
        self.assertEqual(self.room.tracker.zones["SACHA"]["Route 202"], 7)             # (its new catch stays)

    def redo(self, *party):
        """SACHA's Keunotor undone by a Deuxième chance, then her new encounter there (personality 3)
        and its battle, the party after it as given; what the relay says once the battle is over."""
        self.meet("SACHA", 2)
        self.meet("OLGA", 12)
        self.party("SACHA", mon(390, 20, 1), mon(399, 15, 2))
        self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))
        self.use()
        self.party("SACHA", mon(390, 20, 1), mon(399, 0, 2))
        self.meet("SACHA", 3)
        self.hub.update(self.p["SACHA"], {"field": 0})
        self.party("SACHA", *party)
        self.hub.update(self.p["SACHA"], {"field": 1})
        self.assertEqual(self.hub.tick(), [])                                           # (not yet: the party may follow)
        self.clock.now += relay.strategy.REDO_WAIT + 1
        return [(pid, m) for pid, m in self.hub.tick() if m.get("t") == "effect"]

    def test_a_missed_redo_kills_the_teammates_linked_one(self):
        out = self.redo(mon(390, 20, 1), mon(399, 0, 2))
        self.assertEqual([(pid, m["pid"], m["hud"]) for pid, m in out], [(self.p["OLGA"].id, 12, "SOUL-LINK : KEUNOTOR MORT")])
        self.assertTrue(self.room.tracker.mons["OLGA"][12].dead)
        self.assertIn("SACHA a raté sa capture", self.room.log[-1]["text"])

    def test_a_redo_caught_keeps_it_linked(self):
        out = self.redo(mon(390, 20, 1), mon(399, 0, 2), mon(399, 15, 3))
        self.assertEqual(out, [])
        self.assertFalse(self.room.tracker.mons["OLGA"][12].dead)
        self.assertEqual(self.room.tracker.link(self.room.rules, "OLGA", 12), ("SACHA", 3))

    def test_with_a_full_party_the_teammates_stays_usable(self):
        eggs = [[175, 1, 10, 10, 0, 1, 20 + i, 16] for i in range(4)]
        self.assertEqual(self.redo(mon(390, 20, 1), mon(399, 0, 2), *eggs), [])
        self.assertFalse(self.room.tracker.mons["OLGA"][12].dead)
        healed = self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": [mon(390, 20, 11), mon(399, 15, 12)]})
        self.assertEqual([m for _, m in healed if m.get("kind") == "ko"], [])
        self.party("SACHA", mon(390, 20, 1), mon(399, 0, 2), mon(399, 15, 3), *eggs[:3])  # (out of the box)
        self.assertEqual(self.room.tracker.link(self.room.rules, "OLGA", 12), ("SACHA", 3))

    def missed_then_used(self):
        """OLGA's Keunotor dead for SACHA's missed first encounter there, then SACHA's Deuxième
        chance there: what the relay says to the games."""
        self.fight("OLGA", 12, mon(390, 20, 11), mon(399, 15, 12))
        self.fight("SACHA", 2, mon(390, 20, 1))
        self.party("OLGA", mon(390, 20, 11), mon(399, 0, 12))
        self.assertTrue(self.room.tracker.mons["OLGA"][12].dead)
        view = self.hub._second_view(self.room, self.p["SACHA"])
        self.assertEqual(view["normal"], {"fate": "missed", "back": "Keunotor de OLGA"})
        return self.use()

    def test_a_redo_where_the_catch_was_missed_brings_back_the_teammates_one(self):
        out = self.missed_then_used()
        self.assertEqual([m["hud"] for m in out if m.get("kind")], ["DEUXIEME CHANCE : ZONE ROUVERTE", "SOUL-LINK : KEUNOTOR REVIENT"])
        self.assertFalse(self.room.tracker.mons["OLGA"][12].dead)
        healed = self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12))
        self.assertEqual([m["hud"] for m in healed if m.get("kind") == "ko"], ["SOUL-LINK : EN ATTENTE DE SA PAIRE"])
        self.party("OLGA", mon(390, 20, 11), mon(399, 0, 12))
        self.assertEqual(self.fight("SACHA", 3, mon(390, 20, 1), mon(396, 15, 3)), [])
        self.assertEqual([m for m in self.party("OLGA", mon(390, 20, 11), mon(399, 15, 12)) if m.get("kind") == "ko"], [])
        self.assertIn("retrouve sa paire", self.room.log[-1]["text"])

    def test_missed_again_it_dies_again(self):
        self.missed_then_used()
        out = self.fight("SACHA", 3, mon(390, 20, 1))
        self.assertEqual([(m["pid"], m["hud"]) for _, m in out], [(12, "SOUL-LINK : KEUNOTOR MORT")])
        self.assertTrue(self.room.tracker.mons["OLGA"][12].dead)

    def test_a_redo_reopens_the_zone_the_teammate_was_refused(self):
        self.fight("SACHA", 2, mon(390, 20, 1))                                        # (missed, OLGA not there yet)
        self.assertEqual(self.meet("OLGA", 12)[0]["hud"], "SOUL-LINK : PAS DE CAPTURE ICI")
        self.assertEqual(self.hub._second_view(self.room, self.p["SACHA"])["normal"], {"fate": "missed", "reopen": "OLGA"})
        out = self.use()
        self.assertEqual([m["hud"] for m in out if m.get("kind")], ["DEUXIEME CHANCE : ZONE ROUVERTE", "SOUL-LINK : ZONE ROUVERTE"])
        self.assertEqual(self.meet("OLGA", 13)[0]["hud"], "NUZLOCKE : 1RE RENCONTRE ICI")
        self.party("OLGA", mon(390, 20, 11), mon(399, 15, 13))
        self.assertEqual(self.fight("SACHA", 3, mon(390, 20, 1), mon(396, 15, 3)), [])
        self.assertEqual(self.room.tracker.link(self.room.rules, "SACHA", 3), ("OLGA", 13))
        out = self.party("OLGA", mon(390, 20, 11), mon(399, 15, 13), mon(399, 15, 12))  # (the refused one, caught all the same)
        self.assertEqual([(m["pid"], m["hud"]) for m in out if m.get("kind") == "ko"], [(12, "NUZLOCKE : CAPTURE INTERDITE")])

    def test_nothing_done_here_keeps_the_token_and_it_is_a_nuzlockes_only(self):
        with self.assertRaises(relay.RaceError):
            self.use()
        self.assertEqual([it["kind"] for it in self.room.plays.inventory["SACHA"]], ["second"])
        self.hub.set_rules("RACE1", rules.DEFAULT)
        odds = self.hub._odds(self.room, self.p["SACHA"])
        self.assertEqual([w for i, w in enumerate(odds) if fx.effect(i, None)["kind"] == "second"], [0])


if __name__ == "__main__":
    unittest.main()
