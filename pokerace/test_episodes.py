"""Tests for the random events of the episodes: python -m unittest discover pokerace"""
import random
import unittest

import effects as fx
import episodes
import race as race_mod
import rules
import server as relay
from test_effects import Clock
from test_rules import mon

ALL_CAPS = set(fx.GAME_KINDS) | episodes.MOD_KINDS
CALM = {**rules.DEFAULT, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0}  # (no random event)


def only(event_id: str, **more) -> dict:
    """Rules with one random event, every episode."""
    return {**CALM, "event_chance": 100, "event_weights": {e.id: 1 if e.id == event_id else 0 for e in episodes.EVENTS}, **more}


class RulesTest(unittest.TestCase):
    def test_the_chances_and_the_weights_are_checked(self):
        r = rules.check(rules.DEFAULT)
        self.assertEqual((r["event_chance"], r["event_weights"]), (episodes.DEFAULT_CHANCE, episodes.DEFAULT_WEIGHTS))
        self.assertEqual((r["mad_chance"], r["bipolar_chance"], r["mad_minutes"]), (10, 10, 2))
        r = rules.check({**rules.DEFAULT, "event_weights": {"regen": 7, "gone": 3}})  # (one from before: dropped)
        self.assertEqual((r["event_weights"]["regen"], "gone" in r["event_weights"]), (7, False))
        for bad in ({"event_chance": 101}, {"event_chance": True}, {"mad_chance": -1}, {"bipolar_chance": 200},
                    {"mad_minutes": 0}, {"mad_minutes": episodes.MAX_MAD_MINUTES + 1},
                    {"event_weights": {"regen": -1}}, {"event_weights": {"regen": episodes.MAX_WEIGHT + 1}}, {"event_weights": []}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules.check({**rules.DEFAULT, **bad})

    def test_every_event_says_what_it_does_in_the_games_font(self):
        for e in episodes.EVENTS:
            self.assertLessEqual(len(e.hud), 40, e.id)
            self.assertEqual(e.hud, e.hud.upper(), e.id)
            self.assertTrue(e.hud.isascii(), e.id)
            self.assertFalse(e.effect.get("kind") in fx.RELAY_KINDS, e.id)
        self.assertEqual(len({e.id for e in episodes.EVENTS}), len(episodes.EVENTS))


class HubEventsTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3))
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.b, _ = self.hub.join("RACE1", "OLGA", "CPUE")
        self.a.caps = self.b.caps = set(ALL_CAPS)
        self.room = self.hub.rooms["RACE1"]

    def start(self, rules_):
        self.hub.set_rules("RACE1", rules_)
        return self.hub.race_action("RACE1", "start")[1]

    def next_episode(self, rules_=None):
        """The episode played to its end, then the next one started."""
        self.clock.now += self.room.race.left()
        self.hub.tick()
        if rules_ is not None:
            self.hub.set_rules("RACE1", rules_)
        return self.hub.race_action("RACE1", "start")[1]

    def on(self):
        return [e.id for e in self.hub._events_on(self.room)]

    def effects(self, out, kind=None):
        return [(to, m) for to, m in out if m["t"] == "effect" and (kind is None or m["kind"] == kind)]

    def huds(self, out):
        return [m["hud"] for _, m in self.effects(out, "note")]

    def test_no_chance_no_event(self):
        out = self.start(CALM)
        self.assertEqual((self.effects(out), self.on()), ([], []))

    def test_an_event_lasts_the_episode_in_every_game(self):
        out = self.start(only("desert"))
        self.assertEqual(self.on(), ["desert"])
        notes = self.effects(out, "note")
        self.assertEqual(sorted(to for to, _ in notes), sorted([self.a.id, self.b.id]))
        self.assertEqual(notes[0][1]["hud"], "EVENEMENT : DESERT MEDICAL")
        noheal = self.effects(out, "noheal")
        self.assertEqual(len(noheal), 2)
        self.assertEqual(noheal[0][1]["secs"], round(self.room.race.duration))  # (all of the episode)
        self.assertTrue(any("Désert médical" in line["text"] for line in self.room.log))
        self.assertEqual(self.hub.snapshot()["rooms"][0]["event"]["events"][0]["name"], "Désert médical")
        # A player who joins in the middle gets it for the time left.
        self.clock.now += 300
        _, out = self.hub.join("RACE1", "KENJI", "CPUE")
        self.assertEqual(self.effects(out, "noheal")[0][1]["secs"], round(self.room.race.duration) - 300)
        # A reset forgets it.
        self.hub.race_action("RACE1", "reset")
        self.assertIsNone(self.hub.snapshot()["rooms"][0]["event"])

    def test_an_event_is_said_done_once_per_game_in_the_log(self):
        # (Its announcement and its effect have the same words: only the effect's doing is logged,
        # the log has the event in its own words already.)
        out = self.start(only("desert"))
        for to, m in self.effects(out):
            self.hub.effect_done(self.a if to == self.a.id else self.b, {"id": m["id"], "ok": 1, "hud": m["hud"]})
        done = [line["player"] for line in self.room.log if line["text"].startswith("Appliqué")]
        self.assertEqual(sorted(done), ["OLGA", "SACHA"])

    def test_the_regeneration_comes_back_every_five_minutes(self):
        out = self.start(only("regen"))
        self.assertEqual(len(self.effects(out, "heal")), 2)
        self.clock.now += episodes.REPEAT_SECONDS - 1
        self.assertEqual(self.effects(self.hub.tick(), "heal"), [])
        self.clock.now += 1
        self.assertEqual(len(self.effects(self.hub.tick(), "heal")), 2)
        self.assertEqual(self.effects(self.hub.tick(), "heal"), [])  # (once)

    def test_an_event_started_in_an_episode_that_drew_none_keeps_its_own_clock(self):
        # (The organiser's Epidemic after an episode with events and one whose draw gave none: its
        # poison comes again in 5 min, not at once by the earlier episode's clock.)
        self.start(only("regen"))
        self.next_episode(CALM)
        self.clock.now += 60
        self.assertEqual(len(self.effects(self.hub.force_event("RACE1", "epidemic"), "poison")), 2)
        self.assertEqual(self.effects(self.hub.tick(), "poison"), [])
        self.clock.now += episodes.REPEAT_SECONDS
        self.assertEqual(len(self.effects(self.hub.tick(), "poison")), 2)

    def test_an_event_a_game_cannot_do_is_never_drawn(self):
        self.a.caps = set(fx.GAME_KINDS)  # (no trainer levels in SACHA's game yet)
        self.assertNotIn("trainerup", self.hub.events_possible(self.room))
        out = self.start(only("trainerup"))
        self.assertEqual((self.on(), self.effects(out)), ([], []))
        self.a.caps = set(ALL_CAPS)  # (an updated game: from the next episode)
        trainer = self.effects(self.next_episode(), "trainerlv")
        self.assertEqual(len(trainer), 2)
        self.assertEqual((trainer[0][1]["factor"], trainer[0][1]["event"]), (1.2, "trainerup"))

    def test_a_game_of_before_does_what_its_build_did(self):
        self.a.caps = self.b.caps = None
        possible = self.hub.events_possible(self.room)
        self.assertIn("regen", possible)          # (healing: every build)
        self.assertNotIn("night", possible)       # (the night came later)
        self.assertNotIn("doubleexp", possible)

    def test_the_organiser_is_told_why_an_event_cannot_come(self):
        self.a.caps = set(fx.GAME_KINDS)
        self.hub.set_rules("RACE1", {**CALM, "mode": "nuzlocke", "visibility": "all"})
        off = self.hub.events_off(self.room)
        self.assertIn("Nuzlocke", off["hardcore"])           # (a knock-out is a death already)
        self.assertIn("Nuzlocke", off["nocatch"])            # (each zone's catch is the rule itself)
        self.assertIn("Nuzlocke", off["nowild"])             # (a zone crossed then would lose its catch)
        self.hub.set_rules("RACE1", {**CALM, "mode": "nuzlocke_soullink", "visibility": "all", "format": "2v2",
                                     "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI", "MIRA"]}})
        self.assertIn("Nuzlocke", self.hub.events_off(self.room)["nocatch"])
        self.assertIn("Nuzlocke", self.hub.events_off(self.room)["nowild"])
        self.hub.set_rules("RACE1", {**CALM, "mode": "nuzlocke", "visibility": "all"})
        self.assertIn("se voit déjà", off["allsee"])
        self.assertIn("à faire dans le jeu", off["trainerup"])
        self.assertNotIn("desert", off)
        self.assertEqual(self.hub.snapshot()["rooms"][0]["events_off"], off)
        # A room with no game yet: as the builds of this repository do.
        hub = relay.Hub()
        hub.set_rules("EMPTY", CALM)
        empty = hub.rooms["EMPTY"]
        self.assertNotIn("desert", hub.events_off(empty))
        self.assertNotIn("trainerup", hub.events_off(empty))  # (the rules' events: every build does them now)

    def test_the_organiser_starts_an_event_now(self):
        with self.assertRaisesRegex(race_mod.RaceError, "lance"):
            self.hub.force_event("RACE1", "regen")  # (no episode under way)
        self.start({**CALM, "event_chance": 100, "event_weights": {**{e.id: 0 for e in episodes.EVENTS}, "blessed": 1}})
        self.assertEqual(self.on(), ["blessed"])
        out = self.hub.force_event("RACE1", "minefield")  # (in place of the Blessed wheel: they clash)
        self.assertEqual(self.on(), ["minefield"])
        self.assertEqual(sorted(to for to, m in self.effects(out, "note")), sorted([self.a.id, self.b.id]))
        out = self.hub.force_event("RACE1", "regen")      # (beside it)
        self.assertEqual(self.on(), ["minefield", "regen"])
        self.assertEqual(len(self.effects(out, "heal")), 2)
        self.assertTrue(any("déclenché par l'organisation" in line["text"] for line in self.room.log))
        out = self.hub.force_event("RACE1", "wildup")  # (its factor in hundredths too: the games read whole numbers)
        self.assertEqual([(m["factor"], m["pct"]) for _, m in self.effects(out, "wildlv")], [(1.3, 130)] * 2)
        self.hub.set_rules("RACE1", {**CALM, "mode": "nuzlocke"})
        with self.assertRaisesRegex(race_mod.RaceError, "Nuzlocke"):
            self.hub.force_event("RACE1", "hardcore")
        with self.assertRaises(race_mod.RaceError):
            self.hub.force_event("RACE1", "nothing")

    def test_the_organiser_takes_back_an_event_or_a_malus(self):
        self.start({**CALM, "event_chance": 0})
        self.hub.force_event("RACE1", "wildup")
        self.hub.force_event("RACE1", "regen")
        # An event: out of the room's, its effect sent again for 1 second; a heal, never again.
        out = self.hub.stop("RACE1", {"event": "wildup"})
        self.assertEqual(self.on(), ["regen"])
        self.assertEqual([m["secs"] for _, m in self.effects(out, "wildlv")], [1, 1])
        self.assertEqual(self.hub.stop("RACE1", {"event": "regen"}), [])
        self.assertIsNone(self.hub.snapshot()["rooms"][0]["event"])
        self.assertTrue(any("retiré par l'organisation" in line["text"] for line in self.room.log))
        with self.assertRaises(race_mod.RaceError):
            self.hub.stop("RACE1", {"event": "regen"})
        # A lasting malus: listed for the organiser, then stopped the same way.
        self.hub._effects(self.a, {"kind": "freeze", "secs": 30, "bonus": False, "label": "Gel 30 s", "hud": "MALUS : GEL"})
        self.hub._effects(self.b, {"kind": "money", "amount": -500, "bonus": False, "label": "-500 P$", "hud": "MALUS -500"})  # (not lasting)
        listed = self.hub.snapshot()["rooms"][0]["maluses"]
        self.assertEqual([(m["player"], m["label"], m["left"]) for m in listed], [("SACHA", "Gel 30 s", 30)])
        out = self.hub.stop("RACE1", {"malus": listed[0]["id"]})
        self.assertEqual([(to, m["kind"], m["secs"]) for to, m in out], [(self.a.id, "freeze", 1)])
        self.assertEqual(self.hub.snapshot()["rooms"][0]["maluses"], [])
        # Who sees whom is the relay's own: taken back there.
        self.hub._effects(self.a, {"kind": "blind", "bonus": False, "label": "Aveugle", "hud": "MALUS : AVEUGLE"})
        self.assertIn("blind", self.room.vision["SACHA"])
        self.assertEqual(self.hub.stop("RACE1", {"malus": self.hub.snapshot()["rooms"][0]["maluses"][0]["id"]}), [])
        self.assertNotIn("blind", self.room.vision["SACHA"])

    def test_a_legend_comes_only_at_a_streak_of_missions_end(self):
        # (No Legendary offering event: the 4th mission in a row, by default, is the only way to one.)
        self.assertNotIn("legends", episodes.BY_ID)
        self.assertNotIn("legends", self.hub.events_possible(self.room))  # (ALL_CAPS: their games could give one)
        self.assertEqual(rules.DEFAULT["legend_streak"], 4)
        for bad in ({"legend_streak": 1}, {"legend_streak": 11}, {"legend_choices": 1}, {"legend_choices": 7}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules.check({**rules.DEFAULT, **bad})
        self.assertEqual(rules.check({**rules.DEFAULT, "legend_streak": 0})["legend_streak"], 0)

    def test_the_brothers_duel_brings_the_teammates_duel(self):
        hub = relay.Hub(clock=Clock(), rng=random.Random(2))
        teams = {"A": ["SACHA", "OLGA"], "B": ["KENJI", "MIRA"]}
        hub.set_rules("RACE1", {**CALM, "mode": "nuzlocke_soullink", "format": "2v2", "teams": teams})
        p = {n: hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI", "MIRA")}
        for q in p.values():
            hub.update(q, {"money": 3000, "badges": 2})
        room = hub.rooms["RACE1"]
        hub.race_action("RACE1", "start")
        hub.force_event("RACE1", "brothers")
        hub.give("RACE1", "SACHA", next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "duel"))
        first = room.duels[0]
        _, out = hub.duel_action("RACE1", {"id": first.id, "action": "start", "against": "KENJI"})
        brothers = [d for d in room.duels if d.why == "Duel fraternel"]
        self.assertEqual([(d.by, d.rival, d.fighting, d.later) for d in brothers], [("OLGA", "MIRA", False, True)])
        self.assertIn("DUEL FRATERNEL CONTRE MIRA", [m["hud"] for to, m in out if to == p["OLGA"].id and m["t"] == "effect"])
        hub.clock.now += room.race.duration + 1                                      # (both at the episode's end)
        hub.tick()
        self.assertEqual((first.against, brothers[0].fighting), ("KENJI", False))
        hub.duel_action("RACE1", {"id": first.id, "action": "win", "winner": "SACHA"})
        self.assertEqual((brothers[0].by, brothers[0].against), ("OLGA", "MIRA"))  # (next, by itself)
        self.assertEqual(len([d for d in room.duels if d.why]), 1)  # (their duel brings no other)

    def test_the_brothers_duel_with_three_sides_draws_duels_for_all(self):
        hub = relay.Hub(clock=Clock(), rng=random.Random(2))
        hub.set_rules("RACE1", CALM)
        p = {n: hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI", "MIRA")}
        for q in p.values():
            hub.update(q, {"money": 3000, "badges": 1})
        hub.race_action("RACE1", "start")
        self.assertEqual(hub._brothers_way(hub.rooms["RACE1"]), "draw")
        hub.force_event("RACE1", "brothers")
        duels_ = hub.rooms["RACE1"].duels
        self.assertEqual(len(duels_), 2)
        self.assertEqual(sorted(n for d in duels_ for n in (d.by, d.rival)), ["KENJI", "MIRA", "OLGA", "SACHA"])
        # (Two players, one side each: no Brothers' duel to have.)
        two = relay.Hub()
        two.set_rules("DUO", CALM)
        two.join("DUO", "SACHA", "CPUE")
        two.join("DUO", "OLGA", "CPUE")
        self.assertIn("brothers", two.events_off(two.rooms["DUO"]))

    def test_what_undoes_another_never_comes_with_it(self):
        clash = lambda a, b: episodes.clash(episodes.BY_ID[a], episodes.BY_ID[b])
        for a, b in (("blessed", "minefield"), ("regen", "epidemic"), ("nocatch", "easycatch"), ("trainerup", "trainerdown")):
            self.assertTrue(clash(a, b) and clash(b, a), (a, b))
        self.assertFalse(clash("regen", "night"))
        self.assertNotIn("hyper", episodes.BY_ID)  # (the speed effects are retired)

    def test_the_draws_are_the_same_for_everyone(self):
        out = self.start(only("monotype"))
        species = self.effects(out, "wildspecies")
        self.assertEqual(species[0][1]["type"], species[1][1]["type"])
        self.assertTrue(any("type " + episodes.TYPES[species[0][1]["type"]] in line["text"] for line in self.room.log))

    def test_the_cursed_wheel_gives_only_maluses_until_the_next_episode(self):
        self.start(only("cursed"))
        bonuses = lambda: [w for i, w in enumerate(self.hub._odds(self.room, self.a)) if fx.SLOTS[i][0]]
        self.assertFalse(any(bonuses()))
        self.clock.now += self.room.race.left()
        self.hub.tick()  # (the episode's own wheel at its end: still cursed)
        self.assertEqual(self.room.race.state, race_mod.OVER)
        self.assertFalse(any(bonuses()))
        self.hub.set_rules("RACE1", CALM)
        self.hub.race_action("RACE1", "start")
        self.assertTrue(any(bonuses()))

    def test_who_sees_whom(self):
        self.start(only("nosee", visibility="all"))
        self.assertFalse(self.hub._sees(self.room, self.a, self.b))
        self.hub.race_action("RACE1", "reset")
        self.start(only("allsee"))
        self.assertTrue(self.hub._sees(self.room, self.a, self.b))  # (in 1v1, by team: no one, but for the event)

    def test_a_hardcore_knock_out_is_a_death_for_good(self):
        self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1, 10)]})
        self.start(only("hardcore"))
        out = self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 0, 1, 10)]})
        self.assertEqual(self.room.tracker.dead("SACHA"), [1])
        self.assertEqual([(m["kind"], m["hud"]) for _, m in out], [("note", "HARDCORE : OUISTICRAM MORT")])
        # Healed at the next episode, with no event: knocked out again, dead for good, with no words
        # this time (its game said it when it died).
        self.next_episode(CALM)
        out = self.hub.set_party(self.a, {"t": "party", "mons": [mon(390, 20, 1, 10)]})
        self.assertEqual([(m["kind"], m["pid"], m["hud"]) for _, m in out], [("ko", 1, "")])

    def test_the_minefield_tiles_are_maluses(self):
        self.start(only("minefield"))
        odds = self.hub._event_tile_odds(self.room, self.hub._odds(self.room, self.a))
        self.assertFalse(any(w for i, w in enumerate(odds) if fx.SLOTS[i][0]))

    def test_the_weights_choose(self):
        weights = {e.id: 0 for e in episodes.EVENTS}
        weights.update(regen=9, night=1)
        drawn = []
        for _ in range(200):
            self.hub.race_action("RACE1", "reset")  # (a new race: none drawn yet)
            self.start({**CALM, "event_chance": 100, "event_weights": weights})
            drawn += self.on()
        self.assertEqual(set(drawn), {"regen", "night"})
        self.assertGreater(drawn.count("regen"), drawn.count("night") * 3)

    def test_an_event_comes_again_only_once_all_have_come(self):
        weights = {e.id: 0 for e in episodes.EVENTS}
        weights.update(regen=5, night=1, norun=1)
        self.start({**CALM, "event_chance": 100, "event_weights": weights})
        drawn = self.on()
        for _ in range(2):
            self.next_episode()
            drawn += self.on()
        self.assertEqual(sorted(drawn), ["night", "norun", "regen"])  # (three episodes: each of the three once)
        self.next_episode()
        self.assertEqual(len(self.on()), 1)  # (all of them have come: any again)

    def test_the_bipolar_episode_has_four_events_at_once(self):
        out = self.start({**CALM, "bipolar_chance": 100})
        on = self.hub._events_on(self.room)
        self.assertEqual(len(on), episodes.BIPOLAR_COUNT)
        self.assertFalse(any(episodes.clash(a, b) for a in on for b in on if a is not b))
        self.assertIn("EPISODE BIPOLAIRE !", self.huds(out))
        self.assertTrue(self.hub.snapshot()["rooms"][0]["event"]["bipolar"])

    def test_the_mad_episode_changes_its_event_and_says_so_from_the_second(self):
        out = self.start({**CALM, "mad_chance": 100, "mad_minutes": 2})
        first = self.on()
        self.assertEqual(len(first), 1)
        self.assertNotIn("EPISODE FOU !", self.huds(out))  # (not yet)
        self.assertFalse(self.hub.snapshot()["rooms"][0]["event"]["mad"])
        timed = [m for _, m in self.effects(out) if "secs" in m]
        self.assertTrue(all(m["secs"] <= 120 for m in timed))  # (until the change, when the next ones come)
        self.clock.now += 119
        self.assertEqual(self.effects(self.hub.tick(), "note"), [])
        self.clock.now += 1
        out = self.hub.tick()
        self.assertIn("EPISODE FOU !", self.huds(out))
        self.assertNotEqual(self.on(), first)
        self.assertTrue(self.hub.snapshot()["rooms"][0]["event"]["mad"])
        self.clock.now += 120
        self.assertNotIn("EPISODE FOU !", self.huds(self.hub.tick()))  # (said once)
        # The next Mad episode says so again from its own second event, not before.
        self.assertNotIn("EPISODE FOU !", self.huds(self.next_episode()))

    def test_mad_and_bipolar_four_events_that_change(self):
        self.start({**CALM, "mad_chance": 100, "bipolar_chance": 100, "mad_minutes": 3})
        first = set(self.on())
        self.assertEqual(len(first), episodes.BIPOLAR_COUNT)
        self.clock.now += 180
        self.hub.tick()
        self.assertEqual(len(self.on()), episodes.BIPOLAR_COUNT)
        self.assertFalse(first & set(self.on()))  # (none drawn again while others are left)


if __name__ == "__main__":
    unittest.main()
