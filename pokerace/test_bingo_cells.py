"""Every bingo cell, ticked from what a Black 2 game sends the relay (its states, parties,
encounters, battles' ends and potions), as in the race of 21 November 2026: python -m unittest
discover pokerace

Each scenario plays one cell from a fresh grid; the first test fails when a kind of bingo.THEMES
has none."""
import random
import unittest

import bingo
import rules
import server as relay

ROUTE_19, ROUTE_20, FLOCCESY, FLOCCESY_HOUSE, FLOCCESY_CENTER, VIRBANK_CENTER, CASTELIA = 437, 446, 439, 440, 443, 454, 28
RULES = {**rules.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["IRIS"]},
         "wheel": False, "event_chance": 0, "mad_chance": 0, "bipolar_chance": 0, "revenge": False, "bets": False,
         "legend_streak": 0, "leash": 0}
# A party entry: species, level, HP, max HP, status, egg, personality, where it was met.
TEPIG, PURRLOIN, PATRAT = [498, 10, 30, 30, 0, 0, 1, ROUTE_19], [509, 8, 20, 20, 0, 0, 2, ROUTE_19], [504, 9, 22, 22, 0, 0, 3, ROUTE_20]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class BingoCellsTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(5), minutes=20)
        self.p = {n: self.hub.join("RACE1", n, "IREO")[0] for n in ("SACHA", "OLGA", "IRIS")}
        self.room = self.hub.rooms["RACE1"]
        self.hub.set_rules("RACE1", RULES)
        for i, p in enumerate(self.p.values()):
            self.hub.update(p, {"money": 10000, "badges": 1, "progress": 10, "dex": 50, "mx": 0, "map": ROUTE_19, "x": 100 + i, "z": 100})
        self.party("SACHA", TEPIG, PURRLOIN)
        self.party("OLGA", [501, 10, 30, 30, 0, 0, 11, ROUTE_19])
        self.hub.race_action("RACE1", "start")

    # --- what the game sends

    def party(self, name, *mons):
        self.hub.set_party(self.p[name], {"t": "party", "mons": [list(m) for m in mons]})

    def state(self, name, **state):
        self.hub.update(self.p[name], state)

    def wild(self, name, map_=ROUTE_19, fish=0):
        self.hub.encounter(self.p[name], {"t": "encounter", "pid": random.getrandbits(31), "species": 504, "map": map_, "shiny": 0,
                                          "roamer": 0, "balls": 1, "fish": fish, "rolled": 1})

    def battle(self, name, trainer=0, won=1, hurt=0, lead=0, item=0, balls=0):
        self.hub.bingo_battle(self.p[name], relay.check_battle({"t": "battle", "trainer": trainer, "won": won, "hurt": hurt,
                                                                "lead": lead, "item": item, "balls": balls}))

    def later(self, seconds):
        for _ in range(int(seconds)):
            self.clock.now += 1
            self.hub.tick()

    def end(self):
        self.clock.now += self.room.race.left() + 1
        self.hub.tick()

    # --- a grid of one cell to play (and fifteen out of reach)

    def grid(self, name, cell, mate=None, **start):
        p = self.p[name]
        got = bingo.fresh()
        got["up"] = [m[6] for m in p.party if not m[5] and m[2] > 0]
        got["seen_lv"] = {m[6]: m[1] for m in p.party if not m[5]}
        mission = {"kind": "bingo", "text": "Bingo", "episode": self.room.race.episode, "done": False,
                   "cells": [cell] + [{"kind": "wild", "n": 900 + i} for i in range(15)],
                   "start": {"mate": mate, "weak": [], "strong": [], "box": [], "home": {}, "theirs": [], "details": {}, **start},
                   "got": got}
        self.room.plays.missions[name] = mission
        return mission

    def ticked(self, mission):
        return bingo.ticked(mission["cells"], mission["got"])[0]

    def shown(self, name, mission):
        """The cell as the player's page shows it: (have, n)."""
        cell = self.hub._mission_view(self.room, name, mission)["cells"][0]
        return cell["have"], cell["n"]

    # --- the scenarios, one per kind of cell

    def wild_cell(self):
        m = self.grid("SACHA", {"kind": "wild", "n": 2})
        self.wild("SACHA")
        self.assertFalse(self.ticked(m))
        self.wild("SACHA")
        return m

    def zones(self):
        m = self.grid("SACHA", {"kind": "zones", "n": 2})
        self.wild("SACHA", ROUTE_19)
        self.wild("SACHA", ROUTE_19)
        self.assertFalse(self.ticked(m))
        self.wild("SACHA", ROUTE_20)
        return m

    def weak(self):
        m = self.grid("SACHA", {"kind": "weak", "n": 1}, weak=[2])
        self.wild("SACHA")  # (Tepig first: not the weakest)
        self.assertFalse(self.ticked(m))
        self.party("SACHA", PURRLOIN, TEPIG)
        self.wild("SACHA")
        return m

    def strong(self):
        m = self.grid("SACHA", {"kind": "strong", "n": 1}, strong=[1])
        self.wild("SACHA")
        return m

    def box(self):
        m = self.grid("SACHA", {"kind": "box", "n": 1}, box=[3])
        self.party("SACHA", PATRAT, TEPIG)  # (out of the PC, first)
        self.wild("SACHA")
        return m

    def home(self):
        m = self.grid("SACHA", {"kind": "home", "n": 1}, home={1: "Route 19"})
        self.wild("SACHA", ROUTE_20)
        self.assertFalse(self.ticked(m))
        self.wild("SACHA", ROUTE_19)  # (where Tepig was caught)
        return m

    def place(self):
        m = self.grid("SACHA", {"kind": "place", "zone": "Route 20", "n": 2})
        self.wild("SACHA", ROUTE_20)
        self.wild("SACHA", ROUTE_19)
        self.assertFalse(self.ticked(m))
        self.wild("SACHA", ROUTE_20)
        return m

    def status(self):
        m = self.grid("SACHA", {"kind": "status", "n": 1})
        self.wild("SACHA")
        self.assertFalse(self.ticked(m))
        self.party("SACHA", [*TEPIG[:4], 0x08, *TEPIG[5:]], PURRLOIN)  # (poisoned)
        self.wild("SACHA")
        return m

    def fish(self):
        m = self.grid("SACHA", {"kind": "fish", "n": 1})
        self.wild("SACHA")
        self.assertFalse(self.ticked(m))
        self.wild("SACHA", fish=1)
        return m

    def steps(self, kind, mode):
        m = self.grid("SACHA", {"kind": kind, "n": 25})
        for x in (105, 110, 115, 120):  # (20 steps from 100)
            self.state("SACHA", map=ROUTE_19, mx=0, x=x, z=100, mode=mode)
        self.state("SACHA", map=ROUTE_19, mx=0, x=300, z=100, mode=mode)  # (a warp: no step)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", map=ROUTE_19, mx=0, x=305, z=100, mode=mode)
        return m

    def walk(self):
        return self.steps("walk", 0)

    def bike(self):
        return self.steps("bike", 1)

    def surf(self):
        return self.steps("surf", 2)

    def levels(self):
        m = self.grid("SACHA", {"kind": "levels", "n": 3})
        self.party("SACHA", [TEPIG[0], 12, *TEPIG[2:]], PURRLOIN)
        self.assertFalse(self.ticked(m))
        self.party("SACHA", [TEPIG[0], 12, *TEPIG[2:]], [PURRLOIN[0], 9, *PURRLOIN[2:]])
        return m

    def weaklv(self):
        m = self.grid("SACHA", {"kind": "weaklv", "n": 2}, weak=[2])
        self.party("SACHA", [TEPIG[0], 14, *TEPIG[2:]], PURRLOIN)  # (not the weakest's)
        self.assertFalse(self.ticked(m))
        self.party("SACHA", [TEPIG[0], 14, *TEPIG[2:]], [PURRLOIN[0], 10, *PURRLOIN[2:]])
        return m

    def spend(self):
        m = self.grid("SACHA", {"kind": "spend", "n": 500})
        self.state("SACHA", money=9700)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", money=9500)
        return m

    def earn(self):
        m = self.grid("SACHA", {"kind": "earn", "n": 500})
        self.hub._effects(self.p["SACHA"], {"kind": "money", "amount": 300, "hud": "BONUS +300 ARGENT"})
        self.state("SACHA", money=10300)  # (the relay's money: not earned)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", money=10800)
        return m

    def rooms(self):
        m = self.grid("SACHA", {"kind": "rooms", "n": 2})
        self.state("SACHA", map=CASTELIA, mx=132)  # (Castelia City's streets: a grid of their own, no building)
        self.state("SACHA", map=FLOCCESY_HOUSE, mx=26)
        self.state("SACHA", map=FLOCCESY, mx=0)
        self.state("SACHA", map=FLOCCESY_HOUSE, mx=26)  # (the same one again)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", map=FLOCCESY_CENTER, mx=13)
        return m

    def centers(self):
        m = self.grid("SACHA", {"kind": "centers", "n": 2})
        self.state("SACHA", map=FLOCCESY_CENTER, mx=13)
        self.state("SACHA", map=FLOCCESY, mx=0)
        self.state("SACHA", map=FLOCCESY_CENTER, mx=13)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", map=VIRBANK_CENTER, mx=13)
        return m

    def town(self):
        m = self.grid("SACHA", {"kind": "town", "zone": "Floccesy Town", "n": 1})
        self.state("SACHA", map=ROUTE_20, mx=0)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", map=FLOCCESY, mx=0)
        return m

    def trade(self):
        cells = None
        for name, mate, theirs in (("SACHA", "OLGA", [11]), ("OLGA", "SACHA", [1, 2])):
            m = self.grid(name, {"kind": "trade", "n": 1}, mate=mate, theirs=theirs)
            cells = cells or m["cells"]
            m["cells"] = cells  # (one grid for both)
        self.later(1)
        self.assertFalse(self.ticked(self.room.plays.missions["SACHA"]))
        self.party("SACHA", TEPIG, [501, 10, 30, 30, 0, 0, 11, ROUTE_19])  # (Olga's Oshawott, for Purrloin)
        self.later(1)
        return self.room.plays.missions["SACHA"]

    def together(self, kind):
        m = self.grid("SACHA", {"kind": kind, "n": 1}, mate="OLGA")
        self.state("OLGA", map=ROUTE_20, mx=0, x=140, z=100)  # (apart: two zones)
        self.later(2)
        self.state("OLGA", map=ROUTE_19, mx=0, x=110, z=100)  # (together again, 10 tiles apart)
        self.later(bingo.NEAR_SECONDS + 1)
        return m

    def meet(self):
        return self.together("meet")

    def near(self):
        return self.together("near")

    def six(self):
        m = self.grid("SACHA", {"kind": "six", "n": 1})
        self.party("SACHA", *[[504, 5, 20, 20, 0, 0, 20 + i, ROUTE_19] for i in range(5)], [504, 1, 10, 10, 0, 1, 99, 0])
        self.assertFalse(self.ticked(m))  # (an egg is no sixth)
        self.party("SACHA", *[[504, 5, 20, 20, 0, 0, 20 + i, ROUTE_19] for i in range(6)])
        return m

    def noko(self):
        m = self.grid("SACHA", {"kind": "noko", "n": 1})
        self.wild("SACHA")
        self.assertFalse(self.ticked(m))  # (known only at the episode's end)
        self.end()
        return m

    def nopotion(self):
        m = self.grid("SACHA", {"kind": "nopotion", "n": 1})
        self.end()
        return m

    def story(self):
        m = self.grid("SACHA", {"kind": "story", "n": 5})
        self.state("SACHA", progress=13)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", progress=15)
        return m

    def badge(self):
        m = self.grid("SACHA", {"kind": "badge", "n": 1})
        self.state("SACHA", badges=2)
        return m

    def badgeclean(self):
        m = self.grid("SACHA", {"kind": "badgeclean", "n": 1})
        self.state("SACHA", badges=2)
        return m

    def badgesmall(self):
        m = self.grid("SACHA", {"kind": "badgesmall", "n": 1})
        self.state("SACHA", badges=2)  # (two Pokemon: SMALL_TEAM or fewer)
        return m

    def trainers(self):
        m = self.grid("SACHA", {"kind": "trainers", "n": 2})
        self.battle("SACHA", trainer=1, hurt=1, item=1)
        self.battle("SACHA", trainer=1, won=0)  # (lost: no)
        self.battle("SACHA", trainer=0)  # (a wild one: no)
        self.assertFalse(self.ticked(m))
        self.battle("SACHA", trainer=1)
        return m

    def trainerclean(self):
        m = self.grid("SACHA", {"kind": "trainerclean", "n": 1})
        self.battle("SACHA", trainer=1, hurt=1)
        self.assertFalse(self.ticked(m))
        self.battle("SACHA", trainer=1, hurt=0, lead=0)
        return m

    def traineritem(self):
        m = self.grid("SACHA", {"kind": "traineritem", "n": 1})
        self.battle("SACHA", trainer=1, item=1)
        self.assertFalse(self.ticked(m))
        self.battle("SACHA", trainer=1, hurt=1)
        return m

    def wildclean(self):
        m = self.grid("SACHA", {"kind": "wildclean", "n": 2})
        self.battle("SACHA", lead=1)  # (the first one hurt)
        self.battle("SACHA", won=0, balls=1)  # (caught: not beaten)
        self.battle("SACHA", hurt=1)  # (another one hurt: still clean for the first)
        self.assertFalse(self.ticked(m))
        self.battle("SACHA")
        return m

    def balls(self):
        m = self.grid("SACHA", {"kind": "balls", "n": 3})
        self.battle("SACHA", won=0, balls=2)
        self.assertFalse(self.ticked(m))
        self.battle("SACHA", won=0, balls=1)
        return m

    def dex(self):
        m = self.grid("SACHA", {"kind": "dex", "n": 3})
        self.state("SACHA", dex=52)
        self.assertFalse(self.ticked(m))
        self.state("SACHA", dex=53)
        return m

    SCENARIOS = {"wild": wild_cell, "zones": zones, "weak": weak, "strong": strong, "box": box, "home": home, "place": place,
                 "status": status, "fish": fish, "walk": walk, "bike": bike, "surf": surf, "levels": levels, "weaklv": weaklv,
                 "spend": spend, "earn": earn, "rooms": rooms, "centers": centers, "town": town, "trade": trade, "meet": meet,
                 "near": near, "six": six, "noko": noko, "nopotion": nopotion, "story": story, "badge": badge,
                 "badgeclean": badgeclean, "badgesmall": badgesmall, "trainers": trainers, "trainerclean": trainerclean,
                 "traineritem": traineritem, "wildclean": wildclean, "balls": balls, "dex": dex}

    def test_every_kind_of_cell_has_its_scenario(self):
        self.assertEqual(set(self.SCENARIOS), set(bingo.THEMES))

    def test_every_cell_ticks_from_the_games_messages(self):
        for kind, scenario in self.SCENARIOS.items():
            with self.subTest(kind):
                self.setUp()
                mission = scenario(self)
                self.assertTrue(self.ticked(mission), "%s: %s" % (kind, {k: mission["got"].get(k) for k in (kind, "end", "ko", "potion")}))
                have, n = self.shown("SACHA", mission)
                self.assertEqual(have, n)  # (the page's count full)

    def test_what_undoes_the_end_of_episode_cells(self):
        m = self.grid("SACHA", {"kind": "noko", "n": 1})
        self.party("SACHA", TEPIG, [*PURRLOIN[:2], 0, *PURRLOIN[3:]])  # (Purrloin K.O.)
        self.end()
        self.assertFalse(self.ticked(m))
        self.setUp()
        m = self.grid("SACHA", {"kind": "nopotion", "n": 1})
        self.hub.bingo_potion(self.p["SACHA"])
        self.end()
        self.assertFalse(self.ticked(m))
        for kind in ("badgeclean", "badgesmall"):
            self.setUp()
            m = self.grid("SACHA", {"kind": kind, "n": 1})
            if kind == "badgeclean":
                self.party("SACHA", TEPIG, [*PURRLOIN[:2], 0, *PURRLOIN[3:]])  # (a K.O. before the badge)
            else:
                self.party("SACHA", TEPIG, PURRLOIN, PATRAT, [501, 10, 30, 30, 0, 0, 11, ROUTE_19])  # (four Pokemon)
            self.state("SACHA", badges=2)
            self.assertFalse(self.ticked(m), kind)


if __name__ == "__main__":
    unittest.main()
