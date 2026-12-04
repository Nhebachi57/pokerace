"""Tests for the secret missions' bingo grid (bingo.py): python -m unittest discover pokerace"""
import math
import random
import unittest

import bingo
import games


def facts(**over):
    """A player's (strategy.Strategy._bingo_facts): one zone of SAFE's to come back to, two Pokemon,
    default counts for a 20-minute episode, no story pace known, a game of before (no "has")."""
    n = {**bingo.DEFAULTS, "story": ()}
    return {"zones": {"R1"}, "places": {"R1"}, "mons": 2, "box": [], "home": {}, "status": False, "money": 4000,
            "bike": False, "surf": False, "towns": 1, "far": set(), "trade": False, "meet": False, "six": False,
            "badge": False, "story_left": 100, "has": set(), "catch": 0, "fished": False, "n": n, **over}


class BingoTest(unittest.TestCase):
    NEW = {"trainers", "trainerclean", "traineritem", "wildclean", "balls", "nopotion", "dex", "fish"}

    def test_what_only_a_recent_game_tells(self):
        recent = facts(has=set(games.BINGO), catch=math.inf, fished=True)
        self.assertLessEqual(self.NEW, {c["kind"] for c in bingo.options([recent])})
        self.assertFalse({c["kind"] for c in bingo.options([facts()])} & self.NEW)  # (a game of before)
        self.assertFalse({c["kind"] for c in bingo.options([recent, facts()])} & self.NEW)  # (a teammate's of before)
        # No rod of late; two Balls to throw at most (a Nuzlocke's zones), 500 P$ to buy them.
        cells = bingo.options([facts(has=set(games.BINGO), catch=2, money=500)])
        self.assertEqual([c["n"] for c in cells if c["kind"] == "balls"], [2])
        self.assertFalse([c for c in cells if c["kind"] == "fish"])
        self.assertFalse([c for c in bingo.options([facts(has=set(games.BINGO), catch=math.inf, zones=set())])
                          if c["kind"] in ("balls", "wildclean")])  # (no wild battle anywhere)

    def test_no_potion_known_at_the_episodes_end(self):
        cell = {"kind": "nopotion", "n": 1}
        self.assertEqual([bingo.progress(cell, {**bingo.fresh(), **g}) for g in ({}, {"end": True}, {"end": True, "potion": 1})],
                         [0, 1, 0])
        got = bingo.fresh()
        bingo.wild(got, {"weak": [], "box": [], "home": {}}, "R1", None, fish=True)
        self.assertEqual((got["wild"], got["fish"]), (1, 1))
        self.assertEqual(bingo.text({"kind": "dex", "n": 3}), "Vois 3 espèces nouvelles")
        self.assertEqual(bingo.text({"kind": "trainers", "n": 1}), "Bats 1 dresseur")
        self.assertTrue(all(bingo.text({"kind": k, "n": 2}) for k in self.NEW))

    def test_the_lines(self):
        self.assertEqual(len(bingo.LINES), 10)
        self.assertTrue(all(len(set(line)) == bingo.SIZE for line in bingo.LINES))
        self.assertIn((3, 6, 9, 12), bingo.LINES)  # (the other diagonal)

    def test_only_what_both_teammates_can_do(self):
        mine = facts(box=[7], home={1: "R1"}, bike=True, surf=True, status=True, trade=True, meet=True, six=True, towns=3,
                     far={"Town A"}, places={"R1", "R2"}, zones={"R1", "R2"})
        kinds = {c["kind"] for c in bingo.options([mine, facts(money=199, trade=True)])}
        self.assertEqual(kinds, {"wild", "weak", "strong", "place", "walk", "levels", "weaklv", "earn", "rooms", "trade",
                                 "noko"})  # (no 100 P$ to spend for the poorer, one zone, one town)
        self.assertEqual({c["zone"] for c in bingo.options([mine, facts()]) if c["kind"] == "place"}, {"R1"})
        alone = {c["kind"] for c in bingo.options([mine])}
        self.assertLessEqual({"zones", "box", "home", "status", "bike", "surf", "centers", "town", "six"}, alone)
        self.assertFalse(alone & {"trade", "meet", "near"})  # (a teammate's)
        kinds = {c["kind"] for c in bingo.options([facts(zones=set())])}
        self.assertFalse({k for k in kinds if bingo.THEMES[k] == "wild"})  # (no wild battle seen: nowhere)

    def test_the_counts_from_the_episode_or_the_players_pace(self):
        self.assertEqual(bingo.counts("wild", 0, 20, lambda n: n), bingo.WILD)
        self.assertEqual(bingo.counts("wild", 0, 10, lambda n: n // 2), (2, 3, 4, 5))
        self.assertEqual(bingo.counts("walk", 50, 20, lambda n: n), (1000, 1500))  # (50 steps a minute, x1 and x1.5)
        self.assertEqual(bingo.counts("spend", 33, 20, lambda n: n), (700, 1000))  # (rounded to 100 P$)
        self.assertEqual(bingo.counts("story", 0, 20, lambda n: n), ())  # (no pace: no cell)
        self.assertEqual(bingo.counts("story", 0.2, 20, lambda n: n), (5,))  # (4 % an episode, x1.2)
        story = lambda left: [c for c in bingo.options([facts(story_left=left, n={**facts()["n"], "story": (5,)})]) if c["kind"] == "story"]
        self.assertEqual((len(story(5)), len(story(4))), (1, 0))  # (no more than the story has left)
        teams = bingo.options([facts(n={**facts()["n"], "wild": (5, 9)}), facts(n={**facts()["n"], "wild": (6, 7)})])
        self.assertEqual([c["n"] for c in teams if c["kind"] == "wild"], [5, 7])  # (the slower teammate's)

    def test_a_grid_by_themes(self):
        cells = bingo.options([facts(box=[7], home={1: "R1"}, bike=True, surf=True, status=True, towns=3, far={"Town A"},
                                     six=True, badge=True, zones={"R1", "R2"}, n={**facts()["n"], "story": (6,)})])
        themes = {bingo.THEMES[c["kind"]] for c in cells}
        self.assertEqual(len(themes), 8)
        for seed in range(20):
            grid = bingo.grid(random.Random(seed), cells)
            self.assertEqual(len(grid), bingo.CELLS)
            self.assertEqual(len({str(c) for c in grid}), bingo.CELLS)  # (each objective once)
            mine = [bingo.THEMES[c["kind"]] for c in grid]
            self.assertEqual(set(mine), themes)
            over = sum(max(0, mine.count(t) - bingo.CAPS.get(t, bingo.CAP)) for t in themes)
            self.assertLessEqual(over, 1)  # (alone, the caps make 15 cells: "six", "noko" have one each)
            wild = [c["kind"] for c in grid if bingo.THEMES[c["kind"]] == "wild"]
            self.assertEqual(len(set(wild)), len(wild))  # (a theme's kinds before the same one twice)

    def test_too_few_themes_no_grid_and_few_more_cells_each(self):
        self.assertIsNone(bingo.grid(random.Random(1), bingo.options([facts(money=0, mons=1, zones=set())])))  # (5 themes)
        grid = bingo.grid(random.Random(1), bingo.options([facts()]))  # (6 themes: 13 cells by the caps)
        mine = [bingo.THEMES[c["kind"]] for c in grid]
        self.assertEqual(len(mine), bingo.CELLS)
        self.assertEqual(len(set(mine)), 6)
        self.assertLessEqual(mine.count("wild"), 5)  # (walk, noko: 1 or 2 cells each to offer; the others fill)

    def test_the_counters(self):
        got, start = bingo.fresh(), {"weak": [1], "strong": [2], "box": [3], "home": {2: "R1"}}
        bingo.wild(got, start, "R1", [25, 5, 10, 20, 0x40, 0, 2, 0, 0])  # (the strongest, paralysed, caught there)
        bingo.wild(got, start, "R2", None)
        self.assertEqual({k: got[k] for k in ("wild", "weak", "strong", "box", "home", "status")},
                         {"wild": 2, "weak": 0, "strong": 1, "box": 0, "home": 1, "status": 1})
        self.assertEqual(bingo.progress({"kind": "zones", "n": 2}, got), 2)
        self.assertEqual(bingo.progress({"kind": "place", "zone": "R2", "n": 1}, got), 1)
        got["rooms"] += ["a", "b"]
        got["towns"].append("Town A")
        self.assertEqual(bingo.ticked([{"kind": "rooms", "n": 2}, {"kind": "town", "zone": "Town A", "n": 1},
                                       {"kind": "town", "zone": "Town B", "n": 1}], got), [True, True, False])

    def test_no_ko_is_known_at_the_episodes_end(self):
        cell = {"kind": "noko", "n": 1}
        self.assertEqual(bingo.progress(cell, {**bingo.fresh()}), 0)
        self.assertEqual(bingo.progress(cell, {**bingo.fresh(), "end": True}), 1)
        self.assertEqual(bingo.progress(cell, {**bingo.fresh(), "end": True, "ko": 1}), 0)

    def test_a_line_done_by_both(self):
        row = [True] * 4 + [False] * 12
        column = [i % 4 == 0 for i in range(16)]
        self.assertTrue(bingo.line(row))
        self.assertTrue(bingo.line(row, row))
        self.assertTrue(bingo.line(row, column))  # (a line each, not the same)
        self.assertFalse(bingo.line(row, [False] * 16))

    def test_the_words(self):
        self.assertEqual(bingo.text({"kind": "spend", "n": 1500}), "Dépense 1 500 P$")
        self.assertEqual(bingo.text({"kind": "place", "zone": "R1", "n": 1}, "Route 201"), "1 sauvage : Route 201")
        self.assertIn("paire liée avec OLGA", bingo.text({"kind": "trade", "n": 1}, mate="OLGA", soullink=True))
        self.assertEqual(bingo.text({"kind": "town", "zone": "T", "n": 1}, "Ville Griotte"), "Retourne à Ville Griotte")
        self.assertEqual(bingo.text({"kind": "story", "n": 5}), "Avance l'histoire de 5 %")
        self.assertEqual(bingo.text({"kind": "badgesmall", "n": 1}), "Gagne ton prochain badge avec 3 Pokémon au plus")
        self.assertTrue(all(bingo.text({"kind": k, "n": 2, "zone": "R1"}, "R1", "OLGA") for k in bingo.THEMES))


if __name__ == "__main__":
    unittest.main()
