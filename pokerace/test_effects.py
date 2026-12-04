"""Tests for the wheel and the event tiles: python -m unittest discover pokerace"""
import json
import random
import tempfile
import unittest
from pathlib import Path

import effects as fx
import race as race_mod
import server as relay


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


ROUTE = 342  # MAP_HEADER_ROUTE_201


def grid(w=4, h=3):
    """A small outdoors: one route chunk at (1, 1), the rest empty."""
    cells = [fx.EMPTY_CHUNK] * (w * h)
    cells[1 + 1 * w] = ROUTE
    return {"t": "matrix", "mx": 0, "w": w, "h": h, "cells": cells}


class EffectsTest(unittest.TestCase):
    def test_every_prize_is_flat_and_has_its_texts_at_every_tier(self):
        for i, (bonus, _, _) in enumerate(fx.SLOTS):
            for badges in range(9):
                e = fx.effect(i, badges)
                with self.subTest(slot=i, badges=badges, effect=e["label"]):
                    self.assertTrue(all(isinstance(v, (int, str)) for k, v in e.items() if k != "bonus"))
                    self.assertRegex(e["hud"], r"^[A-Z0-9 :+\-./<>!()]+$")  # the overlay's font
                    self.assertTrue(e["hud"].startswith("BONUS" if bonus else "MALUS"))
                    self.assertIs(e["bonus"], bonus)

    def test_prizes_grow_with_the_badges(self):
        self.assertEqual([fx.tier(b) for b in (None, 0, 1, 2, 3, 4, 5, 6, 7, 8, True)], [0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 0])
        money = [fx.effect(0, b)["amount"] for b in (0, 2, 4, 6, 8)]
        self.assertEqual(money, sorted(money))
        self.assertGreater(money[-1], 3 * money[0])
        heals = [fx.effect(2, b)["item"] for b in (0, 2, 4, 6, 8)]
        self.assertEqual(heals, [fx.POTION, fx.SUPER_POTION, fx.HYPER_POTION, fx.MAX_POTION, fx.FULL_RESTORE])
        self.assertEqual(fx.effect(3, 0)["item"], fx.POKE_BALL)
        self.assertEqual(fx.effect(3, 8)["item"], fx.ULTRA_BALL)
        losses = next(i for i, (bonus, _, _) in enumerate(fx.SLOTS) if not bonus)  # (the first malus: money lost)
        self.assertLess(fx.effect(losses, 8)["amount"], fx.effect(losses, 0)["amount"])  # the malus grows too
        self.assertEqual(fx.effect(losses + 2, 5)["item"], fx.HYPER_POTION)             # and takes the tier's item

    def test_each_slot_comes_up_as_often_as_its_weight_says(self):
        rng = random.Random(7)
        odds = [0] * len(fx.SLOTS)
        odds[2], odds[5], odds[-1] = 3, 1, 0.5
        draws = [fx.spin(rng, odds) for _ in range(4000)]
        self.assertEqual(set(draws), {2, 5, len(fx.SLOTS) - 1})               # a weight of 0 never comes up
        self.assertAlmostEqual(draws.count(2) / 4000, 3 / 4.5, delta=0.03)
        self.assertIn(fx.surprise(rng, odds, 4)["label"], {fx.effect(i, 4)["label"] for i in (2, 5, len(fx.SLOTS) - 1)})

    def test_the_organisers_weights_are_checked(self):
        n = len(fx.SLOTS)
        self.assertEqual(fx.check_weights([1] * n), [1] * n)
        for weights in ([1] * (n - 1), [0] * n, [-1] + [1] * (n - 1), [True] + [1] * (n - 1),
                        [float("nan")] + [1] * (n - 1), [5000] + [1] * (n - 1), "1,2", {"bonus": [1] * n}):
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                fx.check_weights(weights)

    def test_the_pages_get_every_tiers_labels(self):
        info = fx.wheel_info()
        self.assertEqual(len(info["labels"]), fx.TIERS)
        self.assertTrue(all(len(labels) == len(fx.SLOTS) for labels in info["labels"]))
        self.assertEqual(info["bonus"].count(True), sum(1 for bonus, _, _ in fx.SLOTS if bonus))
        self.assertEqual(info["labels"][4][2], "2 × Guérison")

    def test_the_players_take_turns_and_tiles_keep_apart(self):
        ev = fx.Events()
        near_a = [(x, z) for x in range(0, 40) for z in range(0, 40)]
        near_b = [(x, z) for x in range(500, 540) for z in range(500, 540)]
        self.assertEqual(ev.scatter(6, [near_a, near_b], random.Random(2)), 6)
        self.assertEqual(sum(t.x < 100 for t in ev.tiles), 3)
        for t in ev.tiles:
            for u in ev.tiles:
                if t is not u:
                    self.assertGreater(max(abs(t.x - u.x), abs(t.z - u.z)), 2 * fx.EVENT_RADIUS)
        self.assertEqual(ev.scatter(3, [[], []], random.Random(2)), 0)  # nowhere to go
        # A reach with room for one tile only: the rest go to the other player.
        ev = fx.Events()
        self.assertEqual(ev.scatter(4, [[(7, 7)], near_b], random.Random(2)), 4)
        self.assertEqual(sum(t.x < 100 for t in ev.tiles), 1)

    def test_a_tile_fires_once_within_its_square(self):
        ev = fx.Events()
        t = ev.add(100, 100)
        self.assertIsNone(ev.step(103, 100, "SACHA", random.Random(3)))
        self.assertIs(ev.step(102, 98, "SACHA", random.Random(3)), t)
        self.assertEqual(t.used_by, "SACHA")
        self.assertIsNone(ev.step(100, 100, "OLGA", random.Random(3)))


class HubEffectsTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(4), walkable={ROUTE})
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")

    def test_the_wheel_leaves_out_what_a_player_cannot_use(self):
        room = self.hub.rooms["RACE1"]
        given = lambda: {fx.effect(i, None)["kind"] for i, w in enumerate(self.hub._odds(room, self.a)) if w}
        self.assertTrue({"heal", "poison", "sleep", "shuffle", "duel", "steal", "rivals_freeze"}.isdisjoint(given()))  # alone, no Pokemon
        self.hub.set_party(self.a, {"t": "party", "mons": [[390, 5, 20, 20, 0, 0, 1, 16]]})
        self.assertIn("heal", given())
        self.assertNotIn("shuffle", given())                       # (one Pokemon: nothing to shuffle)
        self.hub.join("RACE1", "OLGA", "CPUE")
        self.assertIn("steal", given())
        self.assertNotIn("teleport", given())                     # (the game has not said it may be teleported)
        self.hub.update(self.a, {"tp": 1})
        self.assertIn("teleport", given())
        self.hub.update(self.a, {"tp": 0})                        # (now in a building, a cave...)
        self.assertNotIn("teleport", given())

    def test_a_tile_fires_only_while_the_episode_runs(self):
        self.hub.set_rules("RACE1", {**relay.rules_mod.DEFAULT, "stock": False})  # (its bonus at once, not kept)
        self.hub.set_matrix(self.a, grid())
        self.hub.events_action("RACE1", "add", {"x": 40, "z": 40})
        self.assertEqual(self.hub.update(self.a, {"mx": 0, "x": 40, "z": 41}), [])  # not started
        self.hub.race_action("RACE1", "start")
        out = [m for _, m in self.hub.update(self.a, {"mx": 0, "x": 40, "z": 41}) if m["t"] == "effect"]
        self.assertTrue(out)
        self.assertNotIn("label", out[0])
        self.assertIn(out[0]["src"], ("CASE EVENEMENT", "DOUBLE OU RIEN"))   # (where it came from, said in the game)
        self.assertEqual(self.hub.rooms["RACE1"].log[-1]["kind"], "event")
        # Indoors (another matrix) the coordinates are another map's: nothing fires.
        self.hub.events_action("RACE1", "add", {"x": 5, "z": 5})
        self.assertEqual(self.hub.update(self.a, {"mx": 7, "x": 5, "z": 5}), [])

    def test_the_wheel_sends_its_prize_to_that_player_once_it_stops(self):
        clock = self.hub.clock
        spin, out = self.hub.wheel("RACE1", "sacha")
        self.assertEqual([(pid, m["t"], m["secs"]) for pid, m in out], [(self.a.id, "wheel", relay.WHEEL_SECONDS)])  # turning in the game too
        slots = [s.split(":", 2) for s in out[0][1]["slots"].split("|")]
        self.assertEqual(len(slots), sum(1 for w in spin["odds"] if w))        # (the slices with a chance)
        self.assertEqual(slots[out[0][1]["i"]][2], fx.effect(spin["i"], None)["hud"])
        self.assertAlmostEqual(sum(int(s[1]) for s in slots), 1000, delta=len(slots))
        self.assertEqual(spin["player"], "SACHA")
        self.assertEqual((spin["label"], spin["bonus"], spin["tier"]), (fx.effect(spin["i"], None)["label"], fx.SLOTS[spin["i"]][0], 0))
        self.assertEqual(spin["odds"], self.hub._odds(self.hub.rooms["RACE1"], self.a))  # (in 1v1, without the teammate's forfeit)
        self.assertEqual(self.hub.rooms["RACE1"].log, [])           # (nor the log: no spoiling it)
        clock.now += relay.WHEEL_SECONDS - 1
        self.assertEqual([m for _, m in self.hub.tick() if m["t"] == "effect"], [])
        clock.now += 1
        out = [(pid, m) for pid, m in self.hub.tick() if m["t"] == "effect"]
        self.assertEqual([pid for pid, _ in out], [self.a.id])
        self.assertNotIn("bonus", out[0][1])                        # (for the pages only)
        self.assertEqual(self.hub.rooms["RACE1"].log[-1]["kind"], "wheel")
        self.assertEqual([m for _, m in self.hub.tick() if m["t"] == "effect"], [])  # sent once
        with self.assertRaises(race_mod.RaceError):
            self.hub.wheel("RACE1", "NOBODY")

    def test_the_organisers_click_stops_a_wheel_at_once(self):
        spin, (turning,) = self.hub.wheel("RACE1", "SACHA")
        out = self.hub.wheel_stop("RACE1", "sacha")
        self.assertEqual(out[0], (self.a.id, {**turning[1], "secs": 0}))        # the game's wheel stops
        self.assertIn(self.a.id, [pid for pid, m in out if m["t"] == "effect"])  # its prize now
        self.assertTrue(self.hub.rooms["RACE1"].spins[-1]["stopped"])          # and on the pages
        self.hub.clock.now += relay.WHEEL_SECONDS
        self.assertEqual([m for _, m in self.hub.tick() if m["t"] == "effect"], [])  # given once
        with self.assertRaises(race_mod.RaceError):
            self.hub.wheel_stop("RACE1", "SACHA")                               # (none turning now)

    def test_a_whole_wheel_fits_in_a_games_line(self):
        self.hub.update(self.a, {"badges": 8})
        message = self.hub._wheel_message([1] * len(fx.SLOTS), 0, self.a)
        self.assertLess(len(json.dumps(message)), 4096)                        # (mp_net.cpp, MaxLine)

    def test_a_player_who_left_gets_the_wheel_on_coming_back(self):
        clock = self.hub.clock
        self.hub.race_action("RACE1", "start")                      # (the room stays while they are away)
        self.hub.wheel("RACE1", "SACHA")
        self.hub.leave(self.a)
        clock.now += relay.WHEEL_SECONDS
        self.assertEqual([m for _, m in self.hub.tick() if m["t"] == "effect"], [])
        back, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.assertEqual([pid for pid, m in self.hub.tick() if m["t"] == "effect"], [back.id])

    def test_the_organisers_odds_count_for_the_next_spin(self):
        weights = [0] * len(fx.SLOTS)
        weights[3] = 1
        self.hub.set_odds(weights)
        for _ in range(10):
            self.assertEqual(self.hub.wheel("RACE1", "SACHA")[0]["i"], 3)
        self.assertEqual(self.hub.snapshot()["wheel"]["odds"], weights)
        with self.assertRaises(race_mod.RaceError):
            self.hub.set_odds([0] * len(fx.SLOTS))

    def test_the_prize_follows_the_players_badges(self):
        self.hub.set_odds([1] + [0] * (len(fx.SLOTS) - 1))          # always the small money
        self.hub.update(self.a, {"mx": 0, "x": 4, "z": 4, "badges": 6})
        spin, _ = self.hub.wheel("RACE1", "SACHA")
        self.assertEqual((spin["badges"], spin["tier"], spin["label"]), (6, 3, "+7000 P$"))
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][0]["badges"], 6)
        with self.assertRaises(relay.ProtocolError):
            relay.check_state({"badges": 17})  # (HeartGold, SoulSilver: 16)

    def test_the_organiser_gives_one_slot(self):
        self.hub.update(self.a, {"mx": 0, "x": 4, "z": 4, "badges": 8})
        effect, out = self.hub.give("RACE1", "SACHA", 0)
        self.assertEqual((out[0][1]["kind"], out[0][1]["amount"]), ("money", 10000))
        for index in (99, -1, True, "0"):
            with self.subTest(index=index), self.assertRaises(race_mod.RaceError):
                self.hub.give("RACE1", "SACHA", index)

    def test_the_map_is_checked_and_kept_once(self):
        with self.assertRaises(relay.ProtocolError):
            self.hub.set_matrix(self.a, {"mx": 0, "w": 2, "h": 2, "cells": [1, 2, 3]})
        self.hub.set_matrix(self.a, grid())
        self.hub.set_matrix(self.a, {"mx": 0, "w": 1, "h": 1, "cells": [9]})  # the first one stays
        self.assertEqual(self.hub.rooms["RACE1"].matrix["w"], 4)
        with self.assertRaises(race_mod.RaceError):
            self.hub.events_action("RACE1", "scatter", {"count": 0})
        with self.assertRaises(race_mod.RaceError):
            self.hub.events_action("RACE1", "add", {"x": -1, "z": 4})

    def test_scatter_needs_the_map_and_a_player_outdoors(self):
        with self.assertRaisesRegex(race_mod.RaceError, "map"):
            self.hub.events_action("RACE1", "scatter", {"count": 3})
        self.hub.set_matrix(self.a, grid())
        with self.assertRaisesRegex(race_mod.RaceError, "outdoors"):
            self.hub.events_action("RACE1", "scatter", {"count": 3})

    def test_without_the_rom_tiles_go_in_the_maps_within_reach(self):
        self.hub.set_matrix(self.a, grid())
        self.hub.update(self.a, {"mx": 0, "x": 40, "z": 40})
        answer = self.hub.events_action("RACE1", "scatter", {"count": 3})
        self.assertEqual((answer["placed"], answer["terrain"]), (3, False))
        self.assertEqual(answer["steps"], int(race_mod.DEFAULT_MINUTES * fx.STEPS_PER_MINUTE))  # all of the next episode
        for t in self.hub.rooms["RACE1"].events.tiles:
            self.assertTrue(32 <= t.x < 64 and 32 <= t.z < 64)
            self.assertGreaterEqual(max(abs(t.x - 40), abs(t.z - 40)), 8)

    def test_the_reach_shrinks_as_the_episode_runs_out(self):
        clock = self.hub.clock
        self.hub.set_matrix(self.a, grid())
        self.hub.update(self.a, {"mx": 0, "x": 40, "z": 40})
        self.hub.race_action("RACE1", "start")
        clock.now += race_mod.DEFAULT_MINUTES * 60 - 60  # a minute left: 15 steps
        self.assertEqual(self.hub.events_action("RACE1", "scatter", {"count": 1})["steps"], fx.STEPS_PER_MINUTE)
        clock.now += 40
        with self.assertRaisesRegex(race_mod.RaceError, "too little"):
            self.hub.events_action("RACE1", "scatter", {"count": 1})


def slot(kind, **more):
    return next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == kind
                and all(fx.effect(i, None).get(k) == v for k, v in more.items()))


class RivalEffectsTest(unittest.TestCase):
    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(4))
        self.hub.set_rules("RACE1", {"mode": "classic", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI", "MIRA"]}, "catch_up": 0,
                                     "stock": False})  # (the effects at once: the inventory keeps them for later, test_strategy.py)
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI", "MIRA")}
        self.hub.update(self.p["KENJI"], {"badges": 3})
        self.hub.update(self.p["MIRA"], {"badges": 1})

    def sent(self, out):
        names = {p.id: n for n, p in self.p.items()}
        return sorted((names[pid], m["kind"], m.get("secs", m.get("amount"))) for pid, m in out)

    def test_a_blizzard_freezes_the_other_team_only(self):
        _, out = self.hub.give("RACE1", "SACHA", slot("rivals_freeze"))
        self.assertEqual(self.sent(out), [("KENJI", "freeze", 20), ("MIRA", "freeze", 20), ("SACHA", "note", None)])
        # (The Turbos are retired: never drawn, nor given.)
        with self.assertRaises(relay.RaceError):
            self.hub.give("RACE1", "KENJI", slot("rivals_speed"))
        self.assertFalse(any(w for i, w in enumerate(self.hub._odds(self.hub.rooms["RACE1"], self.p["KENJI"]))
                             if fx.effect(i, None)["kind"] in fx.RETIRED_KINDS))

    def test_the_shield_blocks_the_next_malus_even_a_rivals(self):
        self.hub.give("RACE1", "KENJI", slot("shield"))
        _, out = self.hub.give("RACE1", "SACHA", slot("rivals_freeze"))
        self.assertIn(("KENJI", "note", None), self.sent(out))                        # blocked
        self.assertIn(("MIRA", "freeze", 20), self.sent(out))
        self.assertTrue(any("Bouclier" in line["text"] for line in self.hub.rooms["RACE1"].log))
        _, out = self.hub.give("RACE1", "KENJI", slot("fog"))
        self.assertEqual(self.sent(out), [("KENJI", "fog", 60)])                     # used up
        self.hub.give("RACE1", "MIRA", slot("shield"))
        self.assertEqual(self.sent(self.hub.give("RACE1", "MIRA", slot("heal"))[1]), [("MIRA", "heal", None)])  # a bonus goes by

    def test_the_pickpocket_robs_the_rival_furthest_ahead(self):
        self.hub.update(self.p["SACHA"], {"badges": 2})                              # (the prize after the thief's badges)
        amount = fx.effect(slot("steal"), 2)["amount"]
        _, out = self.hub.give("RACE1", "SACHA", slot("steal"))
        self.assertEqual(self.sent(out), [("KENJI", "money", -amount), ("SACHA", "money", amount)])

    def test_the_games_own_new_effects_go_as_they_are(self):
        _, out = self.hub.give("RACE1", "SACHA", slot("lock", keys=1))
        self.assertEqual((out[0][1]["kind"], out[0][1]["keys"], out[0][1]["secs"]), ("lock", 1, 45))
        for kind in ("shuffle", "sleep"):
            self.assertEqual(self.sent(self.hub.give("RACE1", "SACHA", slot(kind))[1]), [("SACHA", kind, None)])


class GridTest(unittest.TestCase):
    def test_a_games_grid_is_kept_for_the_next_time(self):
        with tempfile.TemporaryDirectory() as d:
            hub = relay.Hub(clock=Clock(), grids=Path(d))
            a, _ = hub.join("RACE1", "SACHA", "CPUE")
            self.assertIsNone(hub.rooms["RACE1"].matrix)                 # never sent: nobody went outside
            hub.set_matrix(a, grid())
            again = relay.Hub(clock=Clock(), grids=Path(d))                # the relay started again
            again.join("RACE1", "OLGA", "CPUF")                            # (French Platinum: the same grid)
            self.assertEqual(again.rooms["RACE1"].matrix, hub.rooms["RACE1"].matrix)
            (Path(d) / "CPU.grid.json").write_text("{spoilt", encoding="utf-8")
            third = relay.Hub(clock=Clock(), grids=Path(d))
            third.join("RACE1", "KENJI", "CPUE")
            self.assertIsNone(third.rooms["RACE1"].matrix)                 # as if never sent


if __name__ == "__main__":
    unittest.main()
