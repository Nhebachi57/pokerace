"""Tests for the race's rules (the mutator): python -m unittest discover pokerace"""
import random
import unittest

import effects as fx
import race as race_mod
import rules
import server as relay
from test_effects import ROUTE, Clock, grid

REVIVE_SLOT = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None).get("item") in fx.REVIVE_ITEMS)
TWO_V_TWO = {"mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["sacha", "OLGA"], "B": ["KENJI"]}, "catch_up": 2}


def mon(species, hp, pid, met, level=5):
    return [species, level, hp, 20, 0, 0, pid, met]


class CheckTest(unittest.TestCase):
    def test_a_building_is_a_map_inside_another(self):
        # (Black 2: Castelia City's streets, Join Avenue and Skyarrow Bridge have grids of their own, no building.)
        inside = [rules.inside(h, "bw2_maps.json") for h in (28, 490, 249, 30, 435)]
        self.assertEqual(inside, [False, False, False, True, True])  # (its houses and Aspertia's Pokemon Center are)
        self.assertEqual((rules.inside(6, "platinum_maps.json"), rules.inside(3, "platinum_maps.json")), (True, False))

    def test_the_organisers_rules_are_checked(self):
        self.assertEqual(rules.check(TWO_V_TWO)["teams"], {"A": ["SACHA", "OLGA"], "B": ["KENJI"]})
        # In 1v1 the teams are dropped.
        self.assertEqual(rules.check({**TWO_V_TWO, "mode": "nuzlocke", "format": "1v1"})["teams"], {"A": [], "B": []})
        for bad in ({**TWO_V_TWO, "mode": "nuzlocke_soullink", "format": "1v1"},      # Soul-Link links teammates
                    {**TWO_V_TWO, "mode": "hardcore"},
                    {**TWO_V_TWO, "catch_up": rules.MAX_CATCH_UP + 1},
                    {**TWO_V_TWO, "catch_up": True},
                    {**TWO_V_TWO, "episode_tiles": rules.MAX_EPISODE_TILES + 1},
                    {**TWO_V_TWO, "episode_tiles": -1},
                    {**TWO_V_TWO, "episode_tiles": True},
                    {**TWO_V_TWO, "teams": {"A": ["SACHA"], "B": ["sacha"]}},  # in both teams
                    {**TWO_V_TWO, "teams": {"A": ["A", "B", "C"], "B": []}},
                    {**TWO_V_TWO, "teams": {"A": ["bad/name"], "B": []}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules.check(bad)

    def test_the_side_furthest_behind_by_badges_then_levels(self):
        solo = rules.check(rules.DEFAULT)
        self.assertEqual(rules.trailing(solo, {"SACHA": (2, 40), "OLGA": (1, 90), "KENJI": (1, 30)}), ["KENJI"])
        self.assertEqual(rules.trailing(solo, {"SACHA": (2, 40)}), [])  # nobody to catch up with
        teams = rules.check(TWO_V_TWO)
        # Team A's badges on average (1.5) beat KENJI's 1.
        self.assertEqual(rules.trailing(teams, {"SACHA": (3, 40), "OLGA": (0, 9), "KENJI": (1, 30)}), ["KENJI"])
        self.assertEqual(rules.trailing(teams, {"SACHA": (1, 40), "OLGA": (0, 9), "KENJI": (1, 30)}), ["SACHA", "OLGA"])


class TrackerTest(unittest.TestCase):
    def test_a_nuzlocke_death_is_for_good(self):
        r, t = rules.check({**rules.DEFAULT, "mode": "nuzlocke"}), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 10)])  # (a new game's starter first: Mon.before)
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342)]), ([], []))
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 0, 2, 342)])
        self.assertEqual((len(notes), knock, t.dead("SACHA")), (1, [], [2]))
        # Healed at a Pokemon Center: knocked out again.
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342)])
        self.assertEqual(knock, [("SACHA", 2, "dead")])
        # The game is told once: until the party shows it knocked out, then healed again.
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 0, 2, 342)])[1], [])
        # An egg, and a party from a game without personalities, are left out.
        self.assertEqual(t.update(r, "SACHA", [[390, 5, 0, 20, 0, 1, 9, 342], [390, 5, 0, 20, 0, 0]]), ([], []))

    def test_only_one_of_the_wheels_revives_brings_a_nuzlocke_death_back(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        hub.set_rules("RACE1", {**rules.DEFAULT, "mode": "nuzlocke"})
        ko = lambda out: [m["pid"] for _, m in out if m.get("kind") == "ko"]
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10)]})
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 20, 2, 342)]})
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 0, 2, 342)]})          # dead
        self.assertEqual(ko(hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 20, 2, 342)]})), [2])  # (a Center's healing)
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 0, 2, 342)]})
        hub.revived(a)                                                                    # (none of the wheel's given yet)
        self.assertEqual(ko(hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 10, 2, 342)]})), [2])
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 0, 2, 342)]})
        hub._effects(a, hub._prize(REVIVE_SLOT, a))                                       # the wheel's
        hub.revived(a)                                                                    # (used, its game says)
        self.assertEqual(ko(hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 10, 2, 342)]})), [])
        self.assertEqual(hub.rooms["RACE1"].tracker.dead("SACHA"), [])
        self.assertIn("revient à la vie", hub.rooms["RACE1"].log[-1]["text"])

    def test_each_of_the_wheels_revives_lasts_its_own_minute(self):
        now = [0.0]
        hub = relay.Hub(clock=lambda: now[0])
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        hub.set_rules("RACE1", {**rules.DEFAULT, "mode": "nuzlocke"})
        ko = lambda out: [m["pid"] for _, m in out if m.get("kind") == "ko"]
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10)]})
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 20, 2, 342), mon(399, 20, 3, 342)]})
        hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 0, 2, 342), mon(399, 0, 3, 342)]})  # two dead
        for _ in range(2):
            hub._effects(a, hub._prize(REVIVE_SLOT, a))
        hub.revived(a)
        now[0] = relay.REVIVE_WINDOW - 1
        hub.revived(a)                                                       # (a second one, later)
        now[0] = relay.REVIVE_WINDOW + 1                                     # the first one's minute is over
        out = hub.set_party(a, {"mons": [mon(390, 20, 1, 10), mon(396, 10, 2, 342), mon(399, 10, 3, 342)]})
        self.assertEqual(len(ko(out)), 1)                                    # one back, the other knocked out again

    def test_the_soul_link_s_teammate_gets_a_revive_too(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        hub.set_rules("RACE1", {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "stock": False,
                                "teams": {"A": ["SACHA", "OLGA"], "B": []}})
        revive = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None).get("item") in fx.REVIVE_ITEMS)
        sent = hub._effects(a, hub._prize(revive, a))                        # (the first tier's: a Rappel as it comes)
        items = sorted((pid, m["item"], m["count"]) for pid, m in sent if m.get("kind") == "item")
        self.assertEqual(items, [(a.id, fx.MAX_REVIVE, 1), (b.id, fx.MAX_REVIVE, 1)])  # one Rappel Max each, never more
        mate = next(m for pid, m in sent if pid == b.id and m.get("kind") == "item")
        self.assertIn("LIEN D AME", mate["hud"])                             # (said as the teammate's)

    def test_a_second_capture_at_a_place_is_reported_but_not_the_starter(self):
        r, t = rules.check({**rules.DEFAULT, "mode": "nuzlocke"}), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 342)])
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 342), mon(396, 20, 2, 342)])[0], [])
        notes, _ = t.update(r, "SACHA", [mon(390, 20, 1, 342), mon(396, 20, 2, 342), mon(399, 20, 3, 342)])
        self.assertEqual(len(notes), 1)
        self.assertIn("2e capture", notes[0])

    def test_the_pokemon_there_before_the_race_are_out_of_a_nuzlocke(self):
        r, t = rules.check({**TWO_V_TWO, "mode": "nuzlocke_soullink"}), rules.Tracker()
        # (A used save's first party: its starter and two of before.)
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(509, 20, 2, 124), mon(521, 20, 3, 125)])
        self.assertEqual(knock, [("SACHA", 2, "before"), ("SACHA", 3, "before")])
        self.assertIn("avant la course", notes[0])
        # Out, not dead: knocked out, no death and no link; a catch of the race's afterwards counts.
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(509, 0, 2, 124), mon(504, 20, 4, 124)]), ([], []))
        self.assertEqual(t.dead("SACHA"), [])
        # A new game's lone Pokemon (a randomised starter) stays, and the same save under another name.
        self.assertEqual(t.update(r, "OLGA", [mon(16, 20, 11, 10)])[1], [])
        self.assertEqual(t.update(r, "KENJI", [mon(390, 20, 1, 10), mon(504, 20, 4, 124)])[1], [])

    def test_classic_follows_nothing(self):
        r, t = rules.check(rules.DEFAULT), rules.Tracker()
        t.update(r, "SACHA", [mon(396, 20, 2, 342)])
        self.assertEqual(t.update(r, "SACHA", [mon(396, 0, 2, 342)]), ([], []))
        self.assertEqual(t.update(r, "SACHA", [mon(396, 20, 2, 342)]), ([], []))

    def test_soul_link_takes_the_teammates_pokemon_from_the_same_place(self):
        r, t = rules.check({**TWO_V_TWO, "mode": "nuzlocke_soullink"}), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 10)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10)])
        t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10), mon(399, 20, 12, 342), mon(401, 20, 13, 342)])
        t.update(r, "KENJI", [mon(387, 20, 21, 10)])
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 0, 2, 342)])
        self.assertEqual(knock, [("OLGA", 12, "link")])  # the first caught there, not OLGA's second
        self.assertEqual(t.dead("SACHA"), [2])          # (a Soul-Link is a Nuzlocke: dead)
        # (No Soul-Link without the Nuzlocke: the mode alone of before is played as both.)
        self.assertEqual(rules.check({**TWO_V_TWO, "mode": "soullink"})["mode"], "nuzlocke_soullink")
        self.assertNotIn("soullink", rules.MODES)
        # Once OLGA's game has knocked it out, its fainting does not come back to SACHA.
        self.assertEqual(t.update(r, "OLGA", [mon(393, 20, 11, 10), mon(399, 0, 12, 342)])[1], [])

    def test_a_streaks_legend_is_no_catch_and_waits_for_the_teammates(self):
        r, t = rules.check(TWO_V_TWO), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 10)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10)])
        t.gifts["SACHA"] = [483]  # (Dialga, chosen on her page)
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(483, 50, 2, 10)])  # (made where she stands)
        self.assertTrue(t.mons["SACHA"][2].gift)
        self.assertFalse(any("2e capture" in n for n in notes))       # (no catch: not a 2nd at that place)
        self.assertEqual(knock, [("SACHA", 2, "legend")])              # (no teammate's legend yet: waits, knocked out)
        self.assertIsNone(t.link(r, "SACHA", 1) and None)
        self.assertEqual(t.link(r, "SACHA", 1), ("OLGA", 11))         # (its starter's link is untouched)
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(483, 0, 2, 10)])
        self.assertEqual((knock, t.dead("SACHA")), ([], []))           # (knocked out as it waits: not dead)
        t.gifts["OLGA"] = [484]
        notes, knock = t.update(r, "OLGA", [mon(393, 20, 11, 10), mon(484, 50, 12, 77)])
        self.assertEqual(knock, [])                                    # (linked to SACHA's: both may be used)
        self.assertEqual(t.link(r, "OLGA", 12), ("SACHA", 2))
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(483, 50, 2, 10)])  # (healed)
        self.assertEqual(knock, [])
        self.assertFalse(t.mons["SACHA"][2].waiting)
        # Now they go together, as any linked pair.
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(483, 0, 2, 10)])
        self.assertEqual(knock, [("OLGA", 12, "link")])
        self.assertEqual(t.dead("SACHA"), [2])

    def test_the_soul_links_leash_freezes_the_one_ahead(self):
        clock = Clock()
        hub = relay.Hub(clock=clock, rng=random.Random(1))
        hub.set_rules("RACE1", {**TWO_V_TWO, "leash": 100, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        k, _ = hub.join("RACE1", "KENJI", "CPUE")
        hub.update(a, {"mx": 0, "x": 100, "z": 100, "badges": 2})
        hub.update(b, {"mx": 0, "x": 150, "z": 100, "badges": 1})
        hub.update(k, {"mx": 0, "x": 900, "z": 900, "badges": 0})  # (no teammate: no leash)
        hub.race_action("RACE1", "start")
        sent = lambda out: [(next(p.name for p in (a, b, k) if p.id == to), m["kind"]) for to, m in out if m["t"] == "effect"]
        clock.now += relay.LEASH_CHECK_SECONDS
        self.assertEqual(sent(hub.tick()), [])                           # (50 tiles apart: together)
        hub.update(b, {"x": 185})
        clock.now += relay.LEASH_CHECK_SECONDS
        self.assertEqual(sent(hub.tick()), [("SACHA", "note"), ("OLGA", "note")])  # (85 of 100: a word to both)
        hub.update(b, {"x": 210})
        clock.now += relay.LEASH_CHECK_SECONDS
        out = hub.tick()
        self.assertEqual(sent(out), [("SACHA", "freeze"), ("OLGA", "note")])       # (110: SACHA, ahead, waits)
        self.assertEqual(hub.snapshot()["rooms"][0]["leash"]["SACHA"], {"mate": "OLGA", "apart": 110, "max": 100})
        clock.now += relay.LEASH_CHECK_SECONDS
        again = hub.tick()
        self.assertEqual(sent(again), [("SACHA", "freeze")])                  # (again, as long as it lasts)
        lines = len(hub.rooms["RACE1"].log)
        freeze = next(m for _, m in again if m["t"] == "effect")
        hub.effect_done(a, {"id": freeze["id"], "ok": 1, "hud": freeze["hud"]})
        self.assertEqual(len(hub.rooms["RACE1"].log), lines)                  # (the room's log has it once)
        hub.update(b, {"x": 150})
        clock.now += relay.LEASH_CHECK_SECONDS
        self.assertEqual(sent(hub.tick()), [])
        self.assertTrue(any("de nouveau ensemble" in line["text"] for line in hub.rooms["RACE1"].log))
        # (Out of a Soul-Link, or with the leash at 0: none.)
        hub.set_rules("RACE1", {**TWO_V_TWO, "leash": 0})
        hub.update(b, {"x": 400})
        clock.now += relay.LEASH_CHECK_SECONDS
        self.assertEqual(sent(hub.tick()), [])
        for bad in (31, 641, True, -1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules.check({**TWO_V_TWO, "leash": bad})

    def test_a_games_compass_shows_whom_it_sees_and_the_teammate(self):
        hub = relay.Hub(clock=Clock(), rng=random.Random(1))
        hub.set_rules("RACE1", {**TWO_V_TWO, "leash": 100, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        k, _ = hub.join("RACE1", "KENJI", "CPUE")
        a.caps = b.caps = {"compass"}  # (KENJI: a game of before, which draws none)
        hub.update(a, {"mx": 0, "x": 100, "z": 100})
        hub.update(b, {"mx": 0, "x": 150, "z": 90})
        hub.update(k, {"mx": 0, "x": 90, "z": 130})
        compass = lambda out: {next(p.name for p in (a, b, k) if p.id == to): m["rows"] for to, m in out if m["t"] == "compass"}
        room = hub.rooms["RACE1"]
        kenji = "|KENJI:-10:30:0" if hub._sees(room, a, k) else ""
        self.assertEqual(compass(hub.tick()), {"SACHA": "OLGA:50:-10:100" + kenji,
                                               "OLGA": "SACHA:-50:10:100" + ("|KENJI:-60:40:0" if hub._sees(room, b, k) else "")})
        self.assertEqual(compass(hub.tick()), {})  # (nothing moved: nothing again)
        hub.update(b, {"mx": 3, "x": 2, "z": 2})   # (indoors: where they were last outside)
        self.assertEqual(compass(hub.tick()), {})
        hub.update(b, {"mx": 0, "x": 160, "z": 90})
        self.assertEqual(compass(hub.tick())["SACHA"], "OLGA:60:-10:100" + kenji)

    def test_nuzlocke_soul_link_kills_both(self):
        r, t = rules.check(TWO_V_TWO), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 10)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10)])
        self.assertEqual(t.update(r, "SACHA", [mon(390, 0, 1, 10)])[1], [("OLGA", 11, "link")])
        self.assertEqual((t.dead("SACHA"), t.dead("OLGA")), ([1], [11]))
        # OLGA's was in the PC (or her game had not knocked it out yet): with HP, it is again.
        self.assertEqual(t.update(r, "OLGA", [mon(393, 20, 11, 10)])[1], [("OLGA", 11, "dead")])

    def test_a_traded_pokemon_keeps_its_death_and_its_link(self):
        r, t = rules.check(TWO_V_TWO), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 10)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10), mon(399, 20, 12, 342)])
        # A game's first party is its own, even from a copy of another's save.
        self.assertEqual(t.update(r, "LEO", [mon(393, 20, 11, 10)]), ([], []))
        # SACHA and her teammate swap their linked starters: noted, and no second catch at the place.
        notes, knock = t.update(r, "SACHA", [mon(393, 20, 11, 10)])
        self.assertEqual((len(notes), knock), (1, []))
        self.assertIn("🔁 Échange", notes[0])
        self.assertEqual(t.update(r, "OLGA", [mon(399, 20, 12, 342), mon(390, 20, 1, 10)])[1], [])
        # SACHA's dies in OLGA's game, and takes its link with it, now in SACHA's game.
        notes, knock = t.update(r, "OLGA", [mon(399, 20, 12, 342), mon(390, 0, 1, 10)])
        self.assertEqual(knock, [("SACHA", 11, "link")])
        self.assertEqual((t.dead("SACHA"), t.dead("OLGA")), ([11], [1]))
        # Given back knocked out, it does not die again; healed, SACHA's game knocks it out.
        notes, knock = t.update(r, "SACHA", [mon(390, 0, 1, 10)])
        self.assertEqual((len(notes), knock), (1, []))
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 10)])[1], [("SACHA", 1, "dead")])

    def test_a_trade_with_a_rival_is_reported(self):
        r, t = rules.check({**TWO_V_TWO, "mode": "nuzlocke"}), rules.Tracker()
        t.update(r, "OLGA", [mon(393, 20, 11, 10)])
        t.update(r, "KENJI", [mon(387, 20, 21, 10)])
        notes, knock = t.update(r, "KENJI", [mon(387, 20, 21, 10), mon(393, 20, 11, 10)])
        self.assertEqual((len(notes), knock), (1, []))
        self.assertIn("rivaux", notes[0])

    def test_soul_link_trades_a_pokemon_only_for_its_linked_one(self):
        r, t = rules.check({**TWO_V_TWO, "mode": "nuzlocke_soullink"}), rules.Tracker()
        t.update(r, "SACHA", [mon(390, 20, 1, 10)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10)])
        t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342), mon(403, 20, 3, 500)])
        t.update(r, "OLGA", [mon(393, 20, 11, 10), mon(399, 20, 12, 342)])
        t.update(r, "KENJI", [mon(387, 20, 21, 10)])
        # SACHA gets OLGA's Pokemon from 342 but keeps her own from there: knocked out for good.
        notes, knock = t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342), mon(399, 20, 12, 342)])
        self.assertEqual(knock, [("SACHA", 12, "trade")])
        self.assertIn("lié", notes[0])
        # And OLGA gets one with no link yet (she caught nothing at 500).
        self.assertEqual(t.update(r, "OLGA", [mon(393, 20, 11, 10), mon(403, 20, 3, 500)])[1], [("OLGA", 3, "trade")])
        # Not a death, its link does not fall with it, and healed it is knocked out again.
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342), mon(399, 0, 12, 342)])[1], [])
        self.assertEqual(t.update(r, "SACHA", [mon(390, 20, 1, 10), mon(396, 20, 2, 342), mon(399, 20, 12, 342)])[1],
                         [("SACHA", 12, "trade")])
        self.assertEqual(t.dead("SACHA"), [])
        # From a rival, never.
        self.assertEqual(t.update(r, "KENJI", [mon(387, 20, 21, 10), mon(390, 20, 1, 10)])[1], [("KENJI", 1, "trade")])


class HubRulesTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(4), walkable={ROUTE})
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.b, _ = self.hub.join("RACE1", "OLGA", "CPUE")

    def test_the_rules_change_at_any_time_and_the_deaths_stay_until_a_reset(self):
        self.assertEqual(self.hub.set_rules("race1", TWO_V_TWO)["mode"], "nuzlocke_soullink")
        self.assertEqual(self.hub.snapshot()["rooms"][0]["rules"]["teams"]["A"], ["SACHA", "OLGA"])
        with self.assertRaisesRegex(race_mod.RaceError, "Soul-Link"):
            self.hub.set_rules("RACE1", {**TWO_V_TWO, "format": "1v1"})
        self.hub.race_action("RACE1", "start")
        self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1, 10)]})
        self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 0, 1, 10)]})
        self.hub.set_rules("RACE1", {**TWO_V_TWO, "mode": "nuzlocke"})               # in the middle of an episode
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][0]["dead"], [1])
        # Nuzlocke off: a dead Pokemon healed is left alone.
        self.hub.set_rules("RACE1", {**TWO_V_TWO, "mode": "classic"})
        self.assertEqual(self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1, 10)]}), [])
        self.hub.race_action("RACE1", "reset")
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][0]["dead"], [])

    def test_a_linked_pokemon_is_knocked_out_in_the_teammates_game(self):
        self.hub.set_rules("RACE1", TWO_V_TWO)
        self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1, 10)]})
        self.hub.set_party(self.b, {"t": "party", "mons": [mon(396, 20, 11, 10)]})
        out = self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 0, 1, 10)]})
        self.assertEqual(len(out), 4)  # (then their GAME OVER, none of the team left: test_camps.py)
        (me, said), (to, msg) = out[:2]
        self.assertEqual([m for _, m in out[2:]], [{"t": "gameover", "on": 1}] * 2)
        # His game names the one that died and the pair lost with it; hers says which of hers falls,
        # and with whose: in its font, without the accents.
        self.assertEqual((me, said["kind"], said["hud"], said["hint"]),
                         (self.a.id, "note", "NUZLOCKE : OUISTICRAM MORT", "SA PAIRE ETOURMI DE OLGA EST PERDUE"))
        self.assertEqual((to, msg["t"], msg["kind"], msg["pid"]), (self.b.id, "effect", "ko", 11))
        self.assertEqual((msg["hud"], msg["hint"]), ("LIEN D AME : ETOURMI K.O.", "OUISTICRAM DE SACHA EST TOMBE"))
        room = self.hub.snapshot()["rooms"][0]
        self.assertEqual([p["dead"] for p in room["players"]], [[1], [11]])
        self.assertTrue(any("tombe avec" in line["text"] for line in room["log"]))

    def test_the_rules_start_from_the_parties_known_already(self):
        # (The games send their party again only when it changes: OLGA's will not come back.)
        self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1, 10)]})
        self.hub.set_party(self.b, {"t": "party", "mons": [mon(393, 20, 11, 10), mon(396, 0, 12, 342)]})
        self.hub.set_rules("RACE1", TWO_V_TWO)
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][1]["dead"], [])  # (knocked out before: not dead)
        out = self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 0, 1, 10)]})
        self.assertEqual([(m["kind"], m.get("pid")) for _, m in out], [("note", None), ("ko", 11)])

    def test_an_episodes_start_puts_bonus_tiles_near_who_is_behind(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "catch_up": 2})
        self.hub.set_matrix(self.a, grid())
        self.hub.update(self.a, {"mx": 0, "x": 40, "z": 40, "badges": 0})
        self.hub.update(self.b, {"mx": 0, "x": 40, "z": 40, "badges": 1})
        self.hub.race_action("RACE1", "start")
        tiles = self.hub.rooms["RACE1"].events.tiles
        self.assertEqual((len(tiles), all(t.bonus for t in tiles)), (2, True))
        # A pause and its resume are not a new episode.
        self.hub.race_action("RACE1", "pause")
        self.hub.race_action("RACE1", "start")
        self.assertEqual(len(tiles), 2)

    def test_an_episodes_start_puts_tiles_near_every_player(self):
        # (An organiser's page of before sends no episode_tiles: none, as before.)
        self.assertEqual(rules.check({k: v for k, v in rules.DEFAULT.items() if k != "episode_tiles"})["episode_tiles"], 0)
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "catch_up": 1, "episode_tiles": 2})
        self.hub.set_matrix(self.a, grid())
        self.hub.update(self.a, {"mx": 0, "x": 40, "z": 40, "badges": 0})
        self.hub.update(self.b, {"mx": 0, "x": 40, "z": 40, "badges": 1})
        self.hub.race_action("RACE1", "start")
        room = self.hub.rooms["RACE1"]
        tiles = room.events.tiles
        # One catch-up tile for the one behind, then two for each player, bonuses and maluses alike.
        self.assertEqual((len(tiles), [t.bonus for t in tiles]), (5, [True, False, False, False, False]))
        self.assertEqual(room.log[-1]["player"], relay.EVERYONE)
        self.assertIn("4 case(s)", room.log[-1]["text"])
        # A pause and its resume are not a new episode; the next episode brings more.
        self.hub.race_action("RACE1", "pause")
        self.hub.race_action("RACE1", "start")
        self.assertEqual(len(tiles), 5)
        self.hub.clock.now += race_mod.DEFAULT_MINUTES * 60
        self.hub.tick()
        self.hub.race_action("RACE1", "start")
        self.assertEqual(len(tiles), 10)

    def test_episode_tiles_need_the_map(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "catch_up": 0, "episode_tiles": 2})
        self.hub.race_action("RACE1", "start")  # (no game has sent the map: the log says so)
        room = self.hub.rooms["RACE1"]
        self.assertEqual(room.events.tiles, [])
        self.assertTrue(room.log[-1]["text"].startswith("Pas de cases d'épisode"))

    def test_switched_off_the_wheel_and_the_tiles_do_nothing(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "wheel": False, "events": False, "episode_tiles": 3})
        self.hub.set_matrix(self.a, grid())
        self.hub.update(self.a, {"mx": 0, "x": 40, "z": 40, "badges": 0})
        self.hub.update(self.b, {"mx": 0, "x": 40, "z": 40, "badges": 1})
        with self.assertRaisesRegex(race_mod.RaceError, "off"):
            self.hub.events_action("RACE1", "scatter", {"count": 3})
        self.hub.events_action("RACE1", "add", {"x": 40, "z": 40})
        self.hub.race_action("RACE1", "start")
        room = self.hub.rooms["RACE1"]
        self.assertEqual(len(room.events.tiles), 1)                                   # no catch-up tiles
        self.assertEqual([m for _, m in self.hub.update(self.a, {"x": 40, "z": 40}) if m["t"] == "effect"], [])
        self.hub.clock.now += race_mod.DEFAULT_MINUTES * 60
        self.hub.tick()
        self.assertEqual((room.race.state, room.spins), ("over", []))

    def test_a_catch_up_tile_gives_only_bonuses(self):
        for seed in range(40):
            self.assertTrue(fx.surprise(random.Random(seed), None, 3, bonus_only=True)["bonus"])


def slot(kind):
    return next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == kind)


class VisionTest(unittest.TestCase):
    def test_who_sees_whom(self):
        teams, solo = rules.check(TWO_V_TWO), rules.check(rules.DEFAULT)
        self.assertTrue(rules.sees(teams, {}, 0, "SACHA", "OLGA"))             # teammates
        self.assertFalse(rules.sees(teams, {}, 0, "SACHA", "KENJI"))           # rivals
        self.assertFalse(rules.sees(solo, {}, 0, "SACHA", "OLGA"))             # in 1v1, everyone is
        self.assertTrue(rules.sees({**solo, "visibility": "all"}, {}, 0, "SACHA", "OLGA"))
        blind = {"OLGA": {"blind": 100}}
        self.assertFalse(rules.sees(teams, blind, 50, "SACHA", "OLGA"))        # both ways
        self.assertFalse(rules.sees(teams, blind, 50, "OLGA", "SACHA"))
        self.assertTrue(rules.sees(teams, blind, 100, "SACHA", "OLGA"))        # over
        scout = {"KENJI": {"scout": 100}}
        self.assertTrue(rules.sees(teams, scout, 50, "KENJI", "SACHA"))
        self.assertFalse(rules.sees(teams, scout, 50, "SACHA", "KENJI"))       # one way only

    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(4), walkable={ROUTE})
        self.hub.set_rules("RACE1", {**TWO_V_TWO, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})  # (no random event: test_episodes)
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.b, _ = self.hub.join("RACE1", "OLGA", "CPUE")
        self.k, _ = self.hub.join("RACE1", "KENJI", "CPUE")

    def told(self, out):
        return sorted((pid, m["t"]) for pid, m in out if m["t"] in ("peer", "left"))

    def test_a_player_moves_for_the_teammate_only(self):
        self.assertEqual(self.told(self.hub.update(self.a, {"map": 3, "x": 1, "z": 1})), [(self.b.id, "peer")])
        # A newcomer is shown its teammate only.
        m, out = self.hub.join("RACE1", "MIRA", "CPUE")
        self.assertEqual(self.told(out), [])
        self.hub.set_rules("RACE1", {**TWO_V_TWO, "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI", "MIRA"]}})
        self.hub.update(self.k, {"map": 3, "x": 2, "z": 2})
        self.assertIn((m.id, "peer"), self.told(self.hub.update(self.k, {"x": 3})))

    def test_the_forfeit_hides_teammates_for_an_episode_of_play(self):
        self.hub.update(self.a, {"map": 3, "x": 1, "z": 1})                          # OLGA's game shows SACHA
        self.hub.race_action("RACE1", "start")
        _, out = self.hub.give("RACE1", "SACHA", slot("blind"))
        self.assertEqual(out[0][1]["kind"], "note")                                  # the game only says so
        self.assertEqual(self.told(self.hub.update(self.a, {"x": 2})), [(self.b.id, "left")])
        self.assertEqual(self.told(self.hub.update(self.a, {"x": 3})), [])
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][0]["vision"], {"blind": race_mod.DEFAULT_MINUTES * 60})
        # A pause does not use it up; an episode's playing time does.
        self.hub.race_action("RACE1", "pause")
        self.clock.now += 5000
        self.hub.race_action("RACE1", "start")
        self.assertEqual(self.told(self.hub.update(self.a, {"x": 4})), [])
        self.clock.now += race_mod.DEFAULT_MINUTES * 60
        self.hub.tick()
        self.assertEqual(self.told(self.hub.update(self.a, {"x": 5})), [(self.b.id, "peer")])

    def test_the_scout_bonus_shows_the_rivals_from_the_end_of_an_episode_to_the_end_of_the_next(self):
        self.hub.race_action("RACE1", "start")
        self.clock.now += race_mod.DEFAULT_MINUTES * 60
        self.hub.tick()                                                              # episode 1 over
        self.hub.give("RACE1", "KENJI", slot("scout"))
        self.assertEqual(self.told(self.hub.update(self.a, {"map": 3, "x": 1, "z": 1})), [(self.b.id, "peer"), (self.k.id, "peer")])
        self.assertEqual(self.told(self.hub.update(self.k, {"map": 3, "x": 1, "z": 1})), [])  # one way
        self.hub.race_action("RACE1", "start")
        self.clock.now += race_mod.DEFAULT_MINUTES * 60 - 1
        self.assertIn((self.k.id, "peer"), self.told(self.hub.update(self.a, {"x": 2})))     # all of episode 2
        self.clock.now += 1
        self.hub.tick()
        self.assertIn((self.k.id, "left"), self.told(self.hub.update(self.a, {"x": 3})))

    def test_the_player_pages_map_shows_whom_the_game_shows(self):
        sees = lambda: {p["name"]: p["sees"] for p in self.hub.snapshot()["rooms"][0]["players"]}
        self.assertEqual(sees(), {"SACHA": ["OLGA"], "OLGA": ["SACHA"], "KENJI": []})
        self.hub.race_action("RACE1", "start")
        self.clock.now += race_mod.DEFAULT_MINUTES * 60
        self.hub.tick()
        self.hub.give("RACE1", "KENJI", slot("scout"))
        self.assertEqual(sees()["KENJI"], ["SACHA", "OLGA"])
        self.hub.set_rules("RACE1", {**TWO_V_TWO, "visibility": "all"})
        self.assertEqual(sees()["SACHA"], ["OLGA", "KENJI"])

    def test_the_wheel_leaves_out_what_the_rules_make_pointless(self):
        room = self.hub.rooms["RACE1"]
        self.assertTrue(self.hub._odds(room)[slot("scout")])
        self.assertEqual(self.hub._odds(room)[slot("blind")], 0)      # (retired: the Soul-Link's leash, 21 November 2026)
        self.hub.set_rules("RACE1", {**rules.DEFAULT})                               # 1v1: no teammate to lose
        self.assertEqual((self.hub._odds(room)[slot("blind")], bool(self.hub._odds(room)[slot("scout")])), (0, True))
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "visibility": "all"})
        self.assertEqual([self.hub._odds(room)[slot(k)] for k in rules.VISION], [0, 0])


if __name__ == "__main__":
    unittest.main()
