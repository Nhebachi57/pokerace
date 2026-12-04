"""Tests for the player pages' strategy (strategy.py): python -m unittest discover pokerace"""
import random
import unittest

import bingo
import effects as fx
import rules
import server as relay
import strategy


def slot(kind):
    return next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == kind)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


# The rules as they come, with the bets and the revenge (off by default since 21 November 2026).
ON = {**rules.DEFAULT, "bets": True, "revenge": True}

class StrategyTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3), minutes=1)
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "IRIS")}
        self.room = self.hub.rooms["RACE1"]
        self.hub.set_rules("RACE1", ON)
        for i, p in enumerate(self.p.values()):
            self.hub.update(p, {"money": 10000, "badges": 1, "map": 3})
            # (A Pokemon each: a mission to train it can be given, test_missions.)
            self.hub.set_party(p, {"t": "party", "mons": [[390 + i, 10, 20, 20, 0, 0, 100 + i, 10]]})

    def give(self, name, kind):
        return self.hub.give("RACE1", name, slot(kind))[1]

    def play(self, name, **body):
        return self.hub.play("RACE1", name, body)

    def to(self, out, name):
        return [m for pid, m in out if pid == self.p[name].id and m["t"] == "effect"]

    def later(self, seconds):
        out = []
        for _ in range(int(seconds)):  # (a tick a second, as the potato counts the race's time)
            self.clock.now += 1
            out += self.hub.tick()
        return out

    def inventory(self, name):
        return self.room.plays.inventory.get(name, [])

    def test_a_kept_bonus_is_used_when_the_player_wants(self):
        self.give("SACHA", "shield")
        self.assertEqual([it["kind"] for it in self.inventory("SACHA")], ["shield"])
        self.assertNotIn("SACHA", self.room.shields)
        self.play("SACHA", action="use", item=self.inventory("SACHA")[0]["id"])
        self.assertIn("SACHA", self.room.shields)
        self.assertEqual(self.inventory("SACHA"), [])

    def test_without_the_inventory_a_bonus_is_had_at_once_but_tokens_are_kept(self):
        self.hub.set_rules("RACE1", {**ON, "stock": False})
        self.give("SACHA", "shield")
        self.assertIn("SACHA", self.room.shields)
        self.give("SACHA", "joker")
        self.assertEqual([it["kind"] for it in self.inventory("SACHA")], ["joker"])

    def test_a_sabotage_on_the_rival_chosen(self):
        self.give("SACHA", "sabotage")
        item = self.inventory("SACHA")[0]["id"]
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="use", item=item, target="SACHA")
        out = self.play("SACHA", action="use", item=item, target="olga")
        self.assertTrue(self.to(out, "OLGA"))
        self.assertTrue(any("Sabotage" in e["text"] for e in self.room.log))
        self.assertIn("SABOTAGE DE SACHA", [m.get("src") for pid, m in out if pid == self.p["OLGA"].id])  # (said in OLGA's game)

    def test_the_joker_turns_a_malus_wheel_again(self):
        odds = [0] * len(fx.SLOTS)
        odds[slot("freeze")] = 1
        self.hub.set_odds(odds)
        self.give("SACHA", "joker")
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="joker")  # (no wheel turning)
        spin, out = self.hub.wheel("RACE1", "SACHA")
        # (Their game says a Joker may save it, and the organiser's click lets it turn.)
        self.assertEqual((spin["joker"], out[0][1]["joker"]), (1, 1))
        with self.assertRaisesRegex(relay.RaceError, "Joker"):
            self.hub.wheel_stop("RACE1", "SACHA")
        out = self.play("SACHA", action="joker")
        self.assertEqual([m["t"] for pid, m in out], ["wheel"])
        self.assertEqual(len([p for p in self.hub.pending if p.player == "SACHA"]), 1)
        self.assertEqual(self.inventory("SACHA"), [])
        # (Its Joker played: the wheel turning again stops on a click, and its game says nothing.)
        self.assertNotIn("joker", out[0][1])
        self.hub.wheel_stop("RACE1", "SACHA")

    def test_a_swap_of_two_turning_wheels(self):
        odds = [0] * len(fx.SLOTS)
        odds[0] = 1
        self.hub.set_odds(odds)
        self.give("SACHA", "swap")
        self.hub.wheel("RACE1", "SACHA")
        self.hub.wheel("RACE1", "OLGA")
        theirs = next(p for p in self.hub.pending if p.player == "OLGA")
        theirs.effects = [{"kind": "heal", "label": "marked", "hud": "X"}]
        self.play("SACHA", action="swap", target="OLGA")
        mine = next(p for p in self.hub.pending if p.player == "SACHA")
        self.assertEqual(mine.effects[0]["label"], "marked")

    def test_the_hot_potato_is_passed_and_goes_off(self):
        self.hub.race_action("RACE1", "duration", minutes=5)  # (it counts the race running only)
        self.hub.race_action("RACE1", "start")
        self.give("SACHA", "potato")
        self.assertEqual(self.room.plays.potato["holder"], "SACHA")
        self.play("SACHA", action="pass", target="OLGA")
        with self.assertRaises(relay.RaceError):
            self.play("OLGA", action="pass", target="SACHA")  # (a moment between two passes)
        self.later(strategy.POTATO_GAP + 1)
        self.play("OLGA", action="pass", target="IRIS")
        out = self.later(strategy.POTATO_SECONDS)
        self.assertIsNone(self.room.plays.potato)
        self.assertTrue(self.to(out, "IRIS"))
        self.assertTrue(any("explose sur IRIS" in e["text"] for e in self.room.log))

    def test_the_potato_goes_off_once_and_not_for_its_passer_s_bounty(self):
        self.hub.set_rules("RACE1", {**ON, "stock": False})
        odds = [0] * len(fx.SLOTS)
        odds[slot("potato")], odds[slot("freeze")] = 100, 1
        self.hub.set_odds(odds)
        self.hub.race_action("RACE1", "duration", minutes=5)
        self.hub.race_action("RACE1", "start")
        self.play("SACHA", action="bounty", target="OLGA", amount=1000)
        self.give("SACHA", "potato")
        self.play("SACHA", action="pass", target="OLGA")
        out = self.later(strategy.POTATO_SECONDS)
        self.assertIsNone(self.room.plays.potato)  # (a freeze for OLGA, not a potato over again)
        self.assertTrue(self.to(out, "OLGA"))
        self.assertNotIn(2000, [m.get("amount") for m in self.to(out, "SACHA")])  # (SACHA passed it)
        self.assertIn("SACHA", self.room.plays.bounties)

    def test_no_potato_at_the_wheel_with_no_rival_to_pass_it_to(self):
        self.assertNotEqual(self.hub._odds(self.room, self.p["SACHA"])[slot("potato")], 0)
        hub = relay.Hub(clock=self.clock, rng=random.Random(3), minutes=1)
        alone = hub.join("SOLO", "SACHA", "CPUE")[0]
        self.assertEqual(hub._odds(hub.rooms["SOLO"], alone)[slot("potato")], 0)

    def test_a_chest_opened_and_one_the_relay_opens(self):
        self.give("SACHA", "chests")
        out = self.play("SACHA", action="chest", pick=1)
        self.assertTrue(self.to(out, "SACHA"))
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="chest", pick=0)
        self.give("OLGA", "chests")
        self.assertTrue(self.to(self.later(strategy.CHOICE_SECONDS + 1), "OLGA"))

    def test_the_auction_goes_to_the_best_bid(self):
        self.room.race.duration = 1200
        self.hub.race_action("RACE1", "start")
        self.give("SACHA", "auction")
        out = self.play("OLGA", action="bid", amount=500)
        self.assertEqual({m["hud"] for _, m in out if m["t"] == "effect"}, {"ENCHERE : OLGA MISE 500"})
        self.assertEqual(len([1 for _, m in out if m["t"] == "effect"]), 3)  # (every game, the bidder's too)
        with self.assertRaises(relay.RaceError):
            self.play("IRIS", action="bid", amount=400)
        with self.assertRaises(relay.RaceError):
            self.play("IRIS", action="bid", amount=20000)  # (more than they have)
        self.play("IRIS", action="bid", amount=600)
        out = self.play("OLGA", action="bid", amount=700)
        self.assertIn("ENCHERE : OLGA MONTE A 700", [m["hud"] for _, m in out if m["t"] == "effect"])
        self.later(strategy.AUCTION_SECONDS - 5)
        self.assertIsNotNone(self.room.plays.auction)
        out = self.play("IRIS", action="bid", amount=800)   # (5 s left: back to 15)
        self.assertIn("CHRONO REMIS A 15 S", [m["hint"] for _, m in out if m["t"] == "effect"])
        self.later(10)
        self.assertIsNotNone(self.room.plays.auction)
        out = self.later(6)
        self.assertIn(-800, [m.get("amount") for m in self.to(out, "IRIS")])
        self.assertIsNone(self.room.plays.auction)

    def test_an_auction_won_at_the_pause_starts_with_the_next_episode(self):
        self.room.race.duration = 1200
        self.give("SACHA", "auction")              # (the race not running: a pause's wheel)
        self.assertFalse(self.hub._plays_public(self.room)["auction"]["on"])
        with self.assertRaisesRegex(relay.RaceError, "runs with the race"):
            self.play("OLGA", action="bid", amount=500)
        self.later(300)
        self.assertIsNotNone(self.room.plays.auction)
        self.hub.race_action("RACE1", "start")
        out = self.later(1)
        self.assertIn("ENCHERE OUVERTE : 3 MIN", [m["hud"] for _, m in out if m["t"] == "effect"])
        self.assertEqual(self.hub._plays_public(self.room)["auction"]["left"], strategy.AUCTION_SECONDS - 1)
        self.later(strategy.AUCTION_SECONDS)
        self.assertIsNone(self.room.plays.auction)

    def test_an_auction_saved_before_race_time_keeps_what_it_had_left(self):
        # (Saved on the hub's clock, without "on": 60 s left, then counted in race time.)
        self.room.race.duration = 1200
        self.hub.race_action("RACE1", "start")
        self.room.plays.auction = {"by": "SACHA", "prize": {"label": "Master Ball", "kind": "item", "item": 1, "count": 1},
                                   "bids": {}, "until": self.hub.clock() + 60}
        self.later(1)
        self.assertTrue(self.room.plays.auction["on"])
        self.assertAlmostEqual(self.hub._plays_public(self.room)["auction"]["left"], 59, delta=1)
        self.later(60)
        self.assertIsNone(self.room.plays.auction)

    def test_bets_on_the_next_badge(self):
        self.play("SACHA", action="bet", on="OLGA", amount=1000)
        self.play("IRIS", action="bet", on="SACHA", amount=500)
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="bet", on="IRIS", amount=100)  # (one bet a badge)
        self.later(1)
        self.hub.update(self.p["OLGA"], {"badges": 2})
        self.assertIn(1500, [m.get("amount") for m in self.to(self.later(1), "SACHA")])
        self.assertEqual(self.room.plays.bets, {})

    def test_a_bounty_paid_when_its_rival_takes_a_malus(self):
        self.hub.set_rules("RACE1", {**ON, "stock": False})
        self.play("SACHA", action="bounty", target="OLGA", amount=1000)
        out = self.give("OLGA", "freeze")
        self.assertIn(2000, [m.get("amount") for m in self.to(out, "SACHA")])
        self.assertEqual(self.room.plays.bounties, {})

    def test_no_bet_or_bounty_with_two_sides_and_none_for_its_own_malus(self):
        self.hub.set_rules("RACE1", {**ON, "stock": False})
        self.play("SACHA", action="bounty", target="OLGA", amount=1000)
        self.assertTrue(self.hub._plays_public(self.room)["bets_open"])
        freeze = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "freeze")
        sabotage = {**fx.effect(freeze, None), "bonus": False, "by": "SACHA"}
        out = self.hub._effects(self.p["OLGA"], sabotage)                    # (SACHA's own malus: no)
        self.assertNotIn(2000, [m.get("amount") for m in self.to(out, "SACHA")])
        self.assertIn("SACHA", self.room.plays.bounties)
        out = self.hub._effects(self.p["OLGA"], {**sabotage, "by": "IRIS"})  # (another's: paid)
        self.assertIn(2000, [m.get("amount") for m in self.to(out, "SACHA")])
        self.hub.set_rules("RACE1", {**ON, "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["IRIS"]}})
        with self.assertRaisesRegex(relay.RaceError, "three sides"):
            self.play("IRIS", action="bounty", target="OLGA", amount=500)
        with self.assertRaisesRegex(relay.RaceError, "three sides"):  # (the next badge: one team or the other)
            self.play("IRIS", action="bet", on="OLGA", amount=500)
        self.assertFalse(self.hub._plays_public(self.room)["bets_open"])

    def test_the_last_ones_revenge_on_the_first(self):
        for name, progress in (("SACHA", 50), ("OLGA", 20), ("IRIS", 30)):
            self.hub.update(self.p[name], {"progress": progress})
        self.hub.race_action("RACE1", "start")
        self.later(61)
        revenge = self.room.plays.revenge
        self.assertEqual((revenge["by"], revenge["target"]), ("OLGA", "SACHA"))
        out = self.play("OLGA", action="revenge", pick=0)
        self.assertTrue(self.to(out, "SACHA"))
        self.assertIsNone(self.room.plays.revenge)

    def bingo(self, name, cells=None, **start):
        """A grid for a player this episode, its first row to spend 100 to 400 P$ (the rest out of reach)."""
        cells = cells or [{"kind": "spend", "n": 100 * (i + 1)} for i in range(4)] + [{"kind": "wild", "n": 90 + i} for i in range(12)]
        self.room.plays.missions[name] = {"kind": "bingo", "text": "Bingo", "episode": self.room.race.episode, "done": False, "cells": cells,
                                          "start": {"mate": None, "weak": [], "box": [], "home": {}, "theirs": [], "details": {}, **start},
                                          "got": bingo.fresh()}
        return self.room.plays.missions[name]

    def party(self, name, *mons):
        self.hub.set_party(self.p[name], {"t": "party", "mons": [list(m) for m in mons]})

    @staticmethod
    def wild(hub, player, map_, pid):
        return hub.encounter(player, {"t": "encounter", "pid": pid, "species": 399, "map": map_, "shiny": 0, "roamer": 0, "balls": 1})

    def test_a_secret_mission_done(self):
        self.hub.race_action("RACE1", "start")
        mission = self.bingo("SACHA")
        self.hub.update(self.p["SACHA"], {"money": 9700})  # (300 P$ spent: the first row's last, 400, not yet)
        self.assertEqual((self.to(self.later(1), "SACHA"), mission["done"]), ([], False))
        self.hub.update(self.p["SACHA"], {"money": 9600})
        out = self.later(1)
        self.assertTrue(mission["done"])
        self.assertTrue(self.to(out, "SACHA"))

    def test_a_missions_prize_is_drawn_with_the_organisers_weights(self):
        heal = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "heal")
        weights = [0] * len(fx.SLOTS)
        weights[heal] = 1
        weights[next(i for i in range(len(fx.SLOTS)) if not fx.SLOTS[i][0])] = 9  # (a malus: dropped)
        self.assertEqual(self.hub.set_mission_odds(weights), [1 if i == heal else 0 for i in range(len(fx.SLOTS))])
        with self.assertRaises(relay.RaceError):
            self.hub.set_mission_odds([0 if fx.SLOTS[i][0] else 1 for i in range(len(fx.SLOTS))])  # (no bonus at all)
        self.hub.race_action("RACE1", "start")
        self.bingo("SACHA")
        self.hub.update(self.p["SACHA"], {"money": 9600})
        out = self.later(1)
        self.assertEqual([m["kind"] for m in self.to(out, "SACHA") if m.get("t") == "effect"], ["heal"])
        self.assertEqual(self.hub.snapshot()["missions"]["odds"][heal], 1)

    def test_a_streak_of_missions_gives_better_and_better(self):
        # (No wheel nor random event in the way: only the missions give money here; no legend to end the streak.)
        self.hub.set_rules("RACE1", {**ON, "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0,
                                     "legend_streak": 0})
        money = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "money" and fx.SLOTS[i][0])
        self.hub.set_mission_odds([1 if i == money else 0 for i in range(len(fx.SLOTS))])
        cash = [10000]

        def episode(done: bool):
            self.hub.race_action("RACE1", "start")
            self.bingo("SACHA")
            got = []
            if done:
                cash[0] -= 400
                self.hub.update(self.p["SACHA"], {"money": cash[0]})
                got = [m["amount"] for m in self.to(self.later(1), "SACHA") if m["kind"] == "money"]
            self.clock.now += self.room.race.left()
            self.hub.tick()
            return got, self.room.plays.streaks.get("SACHA", 0)

        # (1 badge: the first tier, +1000 P$; then a tier up, two, then two and doubled.)
        self.assertEqual([episode(True) for _ in range(4)], [([1000], 1), ([2000], 2), ([4000], 3), ([8000], 4)])
        self.assertEqual(episode(False), ([], 4))  # (missed: the streak breaks at the next mission)
        self.assertEqual(episode(True), ([1000], 1))
        self.assertEqual(self.hub.snapshot()["rooms"][0]["plays"]["missions"]["SACHA"]["streak"], 1)

    def test_the_fourth_mission_in_a_row_gives_a_legend_to_choose(self):
        self.hub.set_rules("RACE1", {**ON, "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        self.p["SACHA"].caps = set(fx.GAME_KINDS) | {"givemon"}
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [[390, 30, 50, 50, 0, 0, 1, 10], [396, 41, 50, 50, 0, 0, 2, 11]]})
        self.hub.race_action("RACE1", "start")
        self.room.plays.streaks["SACHA"] = 3
        self.bingo("SACHA")
        self.hub.update(self.p["SACHA"], {"money": 9600})
        out = self.later(1)
        self.assertEqual([m["hud"] for m in self.to(out, "SACHA")], ["BONUS : CHOISIS TON LEGENDAIRE"])
        offer = self.hub.snapshot()["rooms"][0]["plays"]["legends"]["SACHA"]
        self.assertEqual((len(offer["options"]), offer["level"]), (strategy.LEGEND_CHOICES, 41))  # (the best Pokemon's level)
        self.assertTrue(all(o["species"] in relay.games.LEGENDARIES and o["species"] <= 493 for o in offer["options"]))  # (Platinum's Pokedex)
        self.assertNotIn("SACHA", self.room.plays.streaks)  # (the streak's end: it starts again)
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="legend", pick=3)
        out = self.play("SACHA", action="legend", pick=1)
        # (In a legendary egg, its species said: it hatches after 2500 steps, at the best level then.)
        self.assertEqual([m["hud"] for m in self.to(out, "SACHA")], ["BONUS : OEUF LEGENDAIRE"])
        egg = self.hub.snapshot()["rooms"][0]["plays"]["eggs"]["SACHA"]
        self.assertEqual(egg, [{"rarity": "légendaire", "left": 2500, "total": 2500, "species": offer["options"][1]["name"]}])
        self.hub.update(self.p["SACHA"], {"mx": 0, "x": 0, "z": 0})
        out = [m for x in range(1, 2501) for m in self.hub.update(self.p["SACHA"], {"x": x})]
        gift = [m for m in self.to(out, "SACHA") if m["kind"] == "givemon"][0]
        self.assertEqual((gift["species"], gift["level"]), (offer["options"][1]["species"], 41))
        self.assertEqual(self.room.tracker.gifts["SACHA"], [gift["species"]])  # (a legend's: linked to the teammate's legend)
        # A game that cannot give one: the 4th mission's prize is a bonus instead.
        self.room.plays.streaks["OLGA"] = 3
        self.bingo("OLGA")
        self.hub.update(self.p["OLGA"], {"money": 9600})
        self.assertTrue(self.to(self.later(1), "OLGA"))
        self.assertTrue(any("gros bonus à la place" in line["text"] for line in self.room.log))
        self.assertNotIn("OLGA", self.hub.snapshot()["rooms"][0]["plays"]["legends"])

    def test_a_badge_on_noir_2_plus_gives_a_mega_stone_to_choose(self):
        self.hub.set_rules("RACE1", {**ON, "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        sacha = self.p["SACHA"]
        sacha.species = 1025  # (a Black 2 hack: its caps' "species")
        # Gengar and Charizard alive, Gardevoir K.O.: Gengar's and Charizard's two stones first.
        self.hub.set_party(sacha, {"t": "party", "mons": [[94, 30, 50, 50, 0, 0, 1, 10], [6, 30, 50, 50, 0, 0, 2, 11],
                                                           [282, 30, 0, 50, 0, 0, 3, 12]]})
        self.hub.race_action("RACE1", "start")
        out = self.hub.update(sacha, {"badges": 3})  # (two badges at once: two stones, one after the other)
        self.assertEqual([m["hud"] for m in self.to(out, "SACHA")], ["BADGE : CHOISIS TA MEGA-GEMME"])
        offer = [o["item"] for o in self.hub.snapshot()["rooms"][0]["plays"]["stones"]["SACHA"]]
        self.assertEqual(sorted(offer), [639, 643, 661])  # (Ectoplasmite, Dracaufite X and Y)
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="stone", pick=3)
        out = self.play("SACHA", action="stone", pick=offer.index(639))
        gift = [m for m in self.to(out, "SACHA") if m["kind"] == "item"][0]
        self.assertEqual((gift["item"], gift["count"]), (639, 1))
        again = [o["item"] for o in self.hub.snapshot()["rooms"][0]["plays"]["stones"]["SACHA"]]
        self.assertNotIn(639, again)  # (never twice)
        self.assertTrue({643, 661} <= set(again))
        self.play("SACHA", action="stone", pick=0)
        self.assertNotIn("SACHA", self.hub.snapshot()["rooms"][0]["plays"]["stones"])
        # Platinum: no Mega Stones.
        self.hub.update(self.p["OLGA"], {"badges": 2})
        self.assertNotIn("OLGA", self.hub.snapshot()["rooms"][0]["plays"]["stones"])

    def test_a_noir_2_plus_legend_may_be_a_later_ones(self):
        sacha = self.p["SACHA"]
        sacha.caps, sacha.species = set(fx.GAME_KINDS) | {"givemon"}, 1025
        seen = set()
        for _ in range(60):
            self.hub._offer_legend(self.room, sacha, "test")
            seen |= {s for s in self.room.plays.legends["SACHA"]["options"]}
        self.assertTrue(any(s > 649 for s in seen))
        self.assertTrue(seen <= relay.games.LEGENDARIES)

    def sinnoh(self, **more):
        """Sinnoh's start, a map apart each: Twinleaf, Route 201, Sandgem, Route 202, Jubilife (20-minute
        episodes); SACHA in Twinleaf with two Pokemon."""
        hub = relay.Hub(minutes=20, clock=Clock(), rng=random.Random(5), walkable={411, 342, 418, 343, 3})
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        hub.set_rules("RACE1", {**ON, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0, **more})
        hub.set_matrix(a, {"t": "matrix", "mx": 0, "w": 5, "h": 1, "cells": [411, 342, 418, 343, 3]})
        hub.update(a, {"mx": 0, "map": 411, "x": 16, "z": 16, "money": 3000, "badges": 1})
        hub.set_party(a, {"t": "party", "mons": [[390, 12, 20, 20, 0, 0, 1, 10], [396, 9, 20, 20, 0, 0, 2, 10]]})
        return hub, a, hub.rooms["RACE1"]

    def test_a_grid_rests_on_what_the_player_was_seen_doing(self):
        hub, a, room = self.sinnoh()
        self.assertIsNone(hub._draw_mission(room, a))  # (in a town, no wild battle seen yet: nowhere to send them)
        # A wild battle on foot on Route 201, its Pokemon caught; one surfing on Route 202: their Surf's
        # Pokemon may be gone, so not a place to send them.
        self.wild(hub, a, 342, 11)
        hub.update(a, {"mode": 2})
        self.wild(hub, a, 343, 12)
        hub.update(a, {"mode": 0})
        hub.set_party(a, {"t": "party", "mons": [*a.party, [399, 3, 20, 20, 0, 0, 11, 10]]})
        route = rules.zone(342, "platinum_maps.json")
        self.assertEqual(set(room.plays.wild["SACHA"]["zones"]), {route})
        offered = {c["kind"] for c in bingo.options([hub._bingo_facts(room, a, [a])])}
        # (One zone, no bike ridden, no Pokemon in the PC, no teammate, no town far: never those.)
        self.assertEqual(offered, {"wild", "weak", "strong", "home", "place", "walk", "surf", "levels", "weaklv", "spend",
                                   "earn", "rooms", "centers", "noko"})
        mission = hub._draw_mission(room, a)
        themes = [bingo.THEMES[c["kind"]] for c in mission["cells"]]
        self.assertEqual(len(themes), bingo.CELLS)
        self.assertEqual(set(themes), {"wild", "steps", "training", "money", "explore", "nerve"})
        self.assertLessEqual(themes.count("wild"), 4)  # (3, and one more each: six themes alone cannot fill 16 cells)
        self.assertEqual({c["zone"] for c in mission["cells"] if c["kind"] == "place"} - {route}, set())
        start = mission["start"]
        self.assertEqual((start["weak"], start["strong"], start["home"]), ([11], [1], {11: route}))  # (levels 3 and 12)
        self.assertLessEqual({c["n"] for c in mission["cells"] if c["kind"] == "spend"}, {1000, 1500})  # (half of 3000 P$ at most)

    def test_a_grid_none_can_be_drawn_for_is_tried_again_every_ten_seconds(self):
        tries = []
        self.hub._draw_mission = lambda room, p: tries.append(p.name)  # (None: no grid)
        self.room.rules["missions"], self.room.race.episode = True, 1
        for t in (0, 5, 9.9, 10):
            self.clock.now = 1000 + t
            self.hub._assign_missions(self.room)
        self.assertEqual(tries, ["SACHA", "OLGA", "IRIS"] * 2)  # (at 0 and 10 s)

    def test_a_grid_from_the_nuzlockes_zones_or_where_the_player_is(self):
        # A relay started again: no wild battle seen, but the Nuzlocke's first encounters are kept.
        hub, a, room = self.sinnoh(mode="nuzlocke")
        route = rules.zone(342, "platinum_maps.json")
        room.tracker.zones["SACHA"] = {route: 2}
        facts = hub._bingo_facts(room, a, [a])
        self.assertEqual({c["zone"] for c in bingo.options([facts]) if c["kind"] == "place"}, {route})
        self.assertEqual(facts["home"], {2: route})  # (the Pokemon met there, level 9)
        # On Route 201 (one of SAFE's), with nothing seen nor kept: its wild Pokemon, not a place to go to.
        room.tracker.zones["SACHA"] = {}
        hub.update(a, {"map": 342, "x": 48})
        kinds = {c["kind"] for c in bingo.options([hub._bingo_facts(room, a, [a])])}
        self.assertLessEqual({"wild", "weak", "strong"}, kinds)
        self.assertFalse(kinds & {"place", "home"})

    def test_what_a_grid_counts(self):
        self.hub.race_action("RACE1", "start")
        r201, r202 = (rules.zone(h, "platinum_maps.json") for h in (342, 343))
        mission = self.bingo("SACHA", weak=[100], strong=[555], box=[555], home={100: r201})
        got, sacha = mission["got"], self.p["SACHA"]
        self.wild(self.hub, sacha, 342, 11)  # (SACHA's 100 first: the weakest, caught on Route 201)
        self.assertEqual((got["wild"], got["zones"], got["weak"], got["home"], got["box"], got["places"]), (1, [r201], 1, 1, 0, {r201: 1}))
        self.party("SACHA", (391, 5, 20, 20, 0, 0, 555, 10), (390, 10, 20, 20, 0, 0, 100, 10))  # (out of the PC, first)
        self.wild(self.hub, sacha, 343, 12)
        self.assertEqual((got["wild"], got["zones"], got["weak"], got["strong"], got["home"], got["box"]), (2, [r201, r202], 1, 1, 1, 1))
        # Money spent, but not what the relay takes (a malus here).
        self.hub.update(sacha, {"money": 9500})
        self.hub._effects(sacha, {"kind": "money", "amount": -300, "hud": "MALUS -300 ARGENT"})
        self.hub.update(sacha, {"money": 9200})
        self.assertEqual(got["spend"], 500)
        # Steps, by bike or not, on one map: a warp's jump is no step.
        for state in ({"mode": 1, "x": 10, "z": 10}, {"x": 20}, {"x": 100}, {"x": 105}, {"mode": 0, "x": 110}):
            self.hub.update(sacha, state)
        self.assertEqual((got["bike"], got["walk"]), (15, 20))
        self.assertTrue(self.room.plays.wild["SACHA"]["bike"])

    def test_a_teams_grid_is_a_line_from_each(self):
        self.hub.set_rules("RACE1", {**ON, "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["IRIS"]},
                                     "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        self.hub.race_action("RACE1", "start")
        cells = [{"kind": "wild", "n": 90 + i} for i in range(16)]
        cells[0:4] = [{"kind": "spend", "n": 100 * (i + 1)} for i in range(4)]       # (the first row)
        cells[4], cells[8], cells[12] = ({"kind": "bike", "n": n} for n in (1, 2, 3))  # (the first column, with the row's first)
        cells[5] = {"kind": "trade", "n": 1}
        sacha = self.bingo("SACHA", cells, mate="OLGA", theirs=[101])
        olga = self.hub._draw_mission(self.room, self.p["OLGA"])  # (the teammate's grid: the same cells)
        self.assertEqual((olga["cells"], olga["start"]["mate"]), (cells, "SACHA"))
        self.room.plays.missions["OLGA"] = {**olga, "episode": self.room.race.episode, "done": False}
        self.hub.update(self.p["SACHA"], {"money": 9600})
        self.later(1)
        self.assertFalse(sacha["done"])  # (OLGA has no line yet)
        # Each one's page: how far they are on each cell, and their teammate.
        page = self.hub._plays_public(self.room)["missions"]["OLGA"]
        self.assertEqual(page["mate"], "SACHA")
        self.assertEqual([(c["have"], c["mate"], c["n"]) for c in page["cells"][:6]],
                         [(0, 100, 100), (0, 200, 200), (0, 300, 300), (0, 400, 400), (0, 0, 1), (0, 0, 1)])
        self.assertEqual(page["cells"][5]["text"], "Échange un Pokémon avec SACHA (Club Wi-Fi)")
        self.party("SACHA", (390, 10, 20, 20, 0, 0, 100, 10), (391, 11, 20, 20, 0, 0, 101, 10))  # (OLGA's, traded)
        # OLGA's line: the first column, not SACHA's row (any line each).
        for state in ({"money": 9900}, {"mode": 1, "x": 10, "z": 10}, {"x": 13}):
            self.hub.update(self.p["OLGA"], state)
        out = self.later(1)
        self.assertTrue(sacha["done"] and self.room.plays.missions["OLGA"]["done"])
        self.assertEqual(sacha["got"]["trade"], 1)
        self.assertTrue(self.to(out, "SACHA") and self.to(out, "OLGA"))
        self.bingo("IRIS")
        page = self.hub._plays_public(self.room)["missions"]["IRIS"]  # (alone on their team)
        self.assertEqual((page["mate"], page["cells"][0]["mate"]), (None, None))

    def test_what_a_grid_counts_beyond_the_wild(self):
        self.hub.race_action("RACE1", "start")
        mission = self.bingo("SACHA", weak=[100])
        got, sacha = mission["got"], self.p["SACHA"]
        # Levels, the weakest's (100) and all, from the party as the grid saw it first; a K.O.; six Pokemon.
        self.party("SACHA", (390, 10, 20, 20, 0, 0, 100, 10), (391, 20, 30, 30, 0, 0, 101, 10))
        self.party("SACHA", (390, 12, 20, 20, 0, 0, 100, 10), (391, 21, 30, 30, 0, 0, 101, 10))
        self.assertEqual((got["levels"], got["weaklv"], got["ko"]), (3, 2, 0))
        self.party("SACHA", (390, 12, 0, 20, 0, 0, 100, 10), (391, 21, 30, 30, 0, 0, 101, 10))
        self.assertEqual((got["ko"], got["six"]), (1, 0))
        self.party("SACHA", *[(390, 5, 20, 20, 0, 0, 200 + i, 10) for i in range(6)])
        self.assertEqual(got["six"], 1)
        # Money won, not what the relay gives (a bonus here).
        self.hub.update(sacha, {"money": 10500})
        self.hub._effects(sacha, {"kind": "money", "amount": 300, "hud": "BONUS +300 ARGENT"})
        self.hub.update(sacha, {"money": 10800})
        self.assertEqual((got["earn"], got["spend"]), (500, 0))
        # Buildings once each, Pokemon Centers by town, the towns been to, the story's progress.
        for state in ({"map": 3, "mx": 0, "progress": 10}, {"map": 6, "mx": 1}, {"map": 4, "mx": 1}, {"map": 6, "mx": 1},
                      {"map": 418, "mx": 0}, {"map": 420, "mx": 1, "progress": 13}):
            self.hub.update(sacha, state)
        self.assertEqual((got["rooms"], got["centers"], got["story"]), ([6, 4, 420], ["Jubilife City", "Sandgem Town"], 3))
        self.assertEqual(bingo.ticked([{"kind": "town", "zone": "Sandgem Town", "n": 1}, {"kind": "centers", "n": 3}], got),
                         [True, False])

    def test_what_a_grid_counts_from_a_recent_game(self):
        self.hub.race_action("RACE1", "start")
        got, sacha = self.bingo("SACHA")["got"], self.p["SACHA"]
        none = {"t": "battle", "trainer": 0, "won": 1, "hurt": 0, "lead": 0, "item": 0, "balls": 0}
        battle = lambda **b: self.hub.bingo_battle(sacha, relay.check_battle({**none, **b}))
        battle(trainer=1)                   # (a trainer beaten, no HP lost, no item used)
        battle(trainer=1, hurt=1, item=1)   # (one more, with both)
        battle(trainer=1, won=0)            # (lost)
        battle(hurt=1)                      # (a wild one beaten, the first of the party unhurt)
        battle(lead=1, hurt=1, balls=2)     # (the first hurt; two Balls thrown)
        battle(won=0, balls=1)              # (caught or fled: not beaten)
        self.assertEqual(tuple(got[k] for k in ("trainers", "trainerclean", "traineritem", "wildclean", "balls")), (2, 1, 1, 1, 3))
        self.assertEqual(self.room.plays.tally["SACHA"]["trainers"], 2)  # (and the player's pace)
        with self.assertRaises(relay.ProtocolError):
            relay.check_battle({**none, "balls": 100})
        # The Pokedex's species seen, by the state (none back for fewer: a save loaded).
        for dex in (30, 32, 31, 35):
            self.hub.update(sacha, {"dex": dex})
        self.assertEqual(got["dex"], 6)
        # A rod's wild battle; a healing item used.
        self.hub.encounter(sacha, {"t": "encounter", "pid": 7, "species": 399, "map": 342, "shiny": 0, "roamer": 0, "balls": 1, "fish": 1})
        self.assertEqual((got["wild"], got["fish"]), (1, 1))
        self.assertTrue(self.hub._bingo_facts(self.room, sacha, [sacha])["fished"])
        self.hub.bingo_potion(sacha)
        self.assertEqual(bingo.progress({"kind": "nopotion", "n": 1}, {**got, "end": True}), 0)

    def test_balls_only_where_they_can_be_thrown(self):
        hub, a, room = self.sinnoh(mode="nuzlocke")
        hub.update(a, {"map": 342, "x": 48})  # (Route 201, one of SAFE's, its first catch to make)
        catch = lambda: hub._bingo_facts(room, a, [a])["catch"]
        self.assertEqual(catch(), 0)  # (no Ball in the bag seen yet)
        self.wild(hub, a, 342, 2)
        self.assertEqual(room.plays.wild["SACHA"]["balls"], True)
        room.tracker.zones["SACHA"] = {}
        self.assertEqual(catch(), 1)
        room.tracker.zones["SACHA"] = {rules.zone(342, "platinum_maps.json"): 2}
        self.assertEqual(catch(), 0)  # (its first catch made: the game refuses the Balls there)
        room.rules["mode"] = "classic"
        self.assertEqual(catch(), float("inf"))
        hub._event_on = lambda room, event: event == "nocatch"  # (Captures interdites)
        self.assertEqual(catch(), 0)

    def test_the_counts_follow_the_players_pace(self):
        self.hub.race_action("RACE1", "start")
        sacha = self.p["SACHA"]
        usual = self.hub._counts(self.room, sacha)["walk"]
        self.assertEqual(usual, tuple(self.hub._scaled(self.room, n, 1) for n in bingo.WALK))  # (a 1-minute episode's)
        self.room.plays.tally["IRIS"] = {"episode": 0, "left": 60, "spend": -300}  # (an episode before, its end missed)
        self.later(1)
        self.assertEqual(self.room.plays.pace["IRIS"], {"minutes": 1, **{k: 0 for k in bingo.PACED}})
        self.party("SACHA", (390, 12, 20, 20, 0, 0, 100, 10))  # (level 10 at the episode's start)
        for x in (10, 20, 30):
            self.hub.update(sacha, {"mx": 0, "map": 3, "x": x, "z": 5})
        self.assertEqual((self.room.plays.tally["SACHA"]["walk"], self.room.plays.tally["SACHA"]["levels"]), (20, 2))
        self.clock.now += self.room.race.left()
        self.hub.tick()  # (the episode's end: its counts into the player's pace)
        pace = self.room.plays.pace["SACHA"]
        self.assertEqual((round(pace["minutes"]), pace["walk"], self.room.plays.tally), (1, 20, {}))
        self.assertEqual(self.hub._counts(self.room, sacha)["walk"], usual)  # (fewer than PACE_MINUTES measured)
        pace.update(minutes=5, walk=500)  # (100 steps a minute: an episode's, and half again)
        self.assertEqual(self.hub._counts(self.room, sacha)["walk"], (100, 150))
        pace.update(walk=5)  # (next to nothing: half the room's usual at least)
        least = max(bingo.ROUND["walk"], usual[0] // 2)
        self.assertEqual(self.hub._counts(self.room, sacha)["walk"], (least, least))

    def test_the_next_badge_only_when_it_is_tight(self):
        self.hub.race_action("RACE1", "start")
        sacha = self.p["SACHA"]
        self.clock.now += 30  # (1-minute episodes: due in 36 to 66 s)
        for times, due in (([30], False), ([-30, 30], True), ([0, 30], False), ([-90, 30], False), ([-50, 10], True)):
            self.room.plays.badge_times["SACHA"] = times
            self.assertEqual(self.hub._badge_due(self.room, sacha), due, times)  # (60 s, 30 s from the last, 120 s, 40 s)
        # Badges won in a grid: with no K.O. before, with 3 Pokemon at most.
        self.room.plays.badge_times["SACHA"] = []
        got = self.bingo("SACHA")["got"]
        self.hub.update(sacha, {"badges": 2})
        got["ko"] = 1
        self.hub.update(sacha, {"badges": 3})
        self.assertEqual((got["badge"], got["badgeclean"], got["badgesmall"]), (2, 1, 2))
        self.assertEqual(self.room.plays.badge_times["SACHA"], [30.0, 30.0])
        self.hub.update(sacha, {"badges": 8})
        self.room.plays.badge_times["SACHA"] = [-30, 30]
        self.assertFalse(self.hub._badge_due(self.room, sacha))  # (all of them)

    def test_teammates_meet_and_stay_near(self):
        self.hub.set_rules("RACE1", {**ON, "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["IRIS"]},
                                     "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0})
        self.hub.race_action("RACE1", "start")
        self.room.race.duration = 1200
        got = self.bingo("SACHA", mate="OLGA")["got"]
        sacha, olga = self.p["SACHA"], self.p["OLGA"]
        self.hub.update(sacha, {"mx": 0, "map": 342, "x": 100, "z": 100})
        self.hub.update(olga, {"mx": 0, "map": 342, "x": 105, "z": 100})
        self.later(61)
        self.assertEqual((got["meet"], got["near"]), (0, 0))  # (together from the start: nothing done)
        self.hub.update(olga, {"map": 418, "x": 130})
        self.later(2)
        self.assertEqual((got["meet"], got["near"]), (0, 0))
        self.hub.update(olga, {"map": 342, "x": 115})
        self.later(30)
        self.assertEqual((got["meet"], got["near"]), (1, 0))
        self.hub.update(olga, {"mx": 1})  # (indoors: the minute starts again)
        self.later(1)
        self.hub.update(olga, {"mx": 0})
        self.later(59)
        self.assertEqual(got["near"], 0)
        self.later(2)
        self.assertEqual(got["near"], 1)
        # Castelia City, a bridge: outside, on a grid of their own (Black 2): one map, its own tiles.
        got.update(near=0, near_s=0)
        self.hub.update(sacha, {"mx": 132, "map": 40, "x": 10, "z": 10})
        self.hub.update(olga, {"mx": 132, "map": 40, "x": 25, "z": 10})
        self.later(61)
        self.assertEqual(got["near"], 1)
        got.update(near=0, near_s=0)
        self.hub.update(olga, {"map": 41, "x": 12})  # (another map of that grid: its tiles not Sacha's)
        self.later(61)
        self.assertEqual(got["near"], 0)

    def test_no_ko_is_ticked_at_the_episodes_end(self):
        self.hub.set_rules("RACE1", {**ON, "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0,
                                     "legend_streak": 0})
        self.hub.race_action("RACE1", "start")
        cells = [{"kind": "noko", "n": 1}] + [{"kind": "spend", "n": 100 * (i + 1)} for i in range(3)] + \
            [{"kind": "wild", "n": 90 + i} for i in range(12)]
        mission = self.bingo("SACHA", cells)
        self.hub.update(self.p["SACHA"], {"money": 9700})
        self.later(1)
        self.assertFalse(mission["done"])  # (the first row but its "no K.O.")
        self.clock.now += self.room.race.left()
        self.hub.tick()
        self.assertTrue(mission["got"]["end"] and mission["done"])
        self.assertTrue(any("Mission réussie pour SACHA" in line["text"] for line in self.room.log))

    def test_a_town_far_away_only_before_fly(self):
        hub, a, room = self.sinnoh()
        for header in (418, 3):  # (Sandgem, then Jubilife: Twinleaf 4 maps back, Sandgem 2)
            hub.update(a, {"map": header, "x": 16 + 32 * [411, 342, 418, 343, 3].index(header)})
        facts = hub._bingo_facts(room, a, [a])
        self.assertEqual(facts["far"], {"Twinleaf Town", "Sandgem Town"})
        self.assertEqual(facts["towns"], 2)  # (Sandgem, Jubilife: Twinleaf has no Pokemon Center)
        hub.update(a, {"map": 418, "x": 80})
        self.assertEqual(hub._bingo_facts(room, a, [a])["far"], {"Twinleaf Town", "Jubilife City"})  # (not where they are)
        hub.update(a, {"badges": 4})  # (Fly, in Platinum)
        self.assertEqual(hub._bingo_facts(room, a, [a])["far"], set())

    def test_the_spy_and_the_page(self):
        self.give("SACHA", "spy")
        self.play("SACHA", action="use", item=self.inventory("SACHA")[0]["id"], target="IRIS")
        page = self.hub.snapshot()["rooms"][0]["plays"]
        self.assertEqual(page["spies"]["SACHA"]["target"], "IRIS")
        self.assertEqual(page["inventory"]["SACHA"], [])

    def test_money_from_a_game_that_says_it(self):
        self.p["SACHA"].state.pop("money")
        with self.assertRaises(relay.RaceError):
            self.play("SACHA", action="bet", on="OLGA", amount=500)


if __name__ == "__main__":
    unittest.main()
