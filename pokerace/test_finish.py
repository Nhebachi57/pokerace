"""Tests for the finish line and the episodes' recaps: python -m unittest discover pokerace"""
import random
import unittest

import rules
import server as relay
from test_effects import Clock


def team(*levels):
    return [[390, level, 20, 20, 0, 0, i + 1, 16] for i, level in enumerate(levels)]


class FinishTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3))
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI")}
        self.room = self.hub.rooms["RACE1"]
        for p in self.p.values():
            self.hub.update(p, {"league": 0})

    def huds(self, out):
        names = {p.id: n for n, p in self.p.items()}
        return {names[pid]: m["hud"] for pid, m in out if m["t"] == "effect"}

    def test_the_first_in_the_hall_of_fame_wins(self):
        self.hub.race_action("RACE1", "start")
        out = self.hub.update(self.p["OLGA"], {"league": 1})
        self.assertEqual(self.huds(out), {"OLGA": "BONUS : PANTHEON ! 1ER DE LA COURSE",
                                          "SACHA": "COURSE : OLGA 1ER AU PANTHEON", "KENJI": "COURSE : OLGA 1ER AU PANTHEON"})
        self.assertIn("vainqueur", self.room.log[-1]["text"])
        out = self.hub.update(self.p["SACHA"], {"league": 1})
        self.assertEqual(self.huds(out)["SACHA"], "BONUS : PANTHEON ! 2E")
        self.assertEqual([f["name"] for f in self.hub.snapshot()["rooms"][0]["finish"]], ["OLGA", "SACHA"])
        self.assertEqual(self.hub.update(self.p["OLGA"], {"league": 1}), [])  # (once)

    def test_an_arrived_player_has_done_the_whole_story(self):
        # (Black and White count the Hall of Fame of their own run only: restarted, the game says
        # 82 % from its 8 badges.)
        self.hub.race_action("RACE1", "start")
        self.hub.update(self.p["OLGA"], {"league": 1, "progress": 100})
        self.hub.update(self.p["OLGA"], {"progress": 82})
        self.hub.update(self.p["SACHA"], {"progress": 82})
        progress = {p["name"]: p.get("progress") for p in self.hub.snapshot()["rooms"][0]["players"]}
        self.assertEqual((progress["OLGA"], progress["SACHA"]), (100, 82))

    def test_a_save_already_through_is_no_arrival(self):
        mira = self.hub.join("RACE1", "MIRA", "CPUE")[0]
        self.hub.race_action("RACE1", "start")
        self.hub.update(mira, {"league": 1})                # its first word: cleared long ago
        self.assertEqual(self.room.finish, [])

    def test_nothing_counts_before_the_race(self):
        self.hub.update(self.p["OLGA"], {"league": 1})
        self.assertEqual(self.room.finish, [])

    def test_a_team_wins_when_all_its_players_are_in(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI"]}})
        self.hub.race_action("RACE1", "start")
        out = self.hub.update(self.p["OLGA"], {"league": 1})  # (half of team A: no winner yet)
        self.assertEqual(self.huds(out), {"OLGA": "BONUS : PANTHEON ! ATTENDS TON EQUIPE", "SACHA": "COURSE : OLGA AU PANTHEON, A TOI !",
                                          "KENJI": "COURSE : OLGA AU PANTHEON (EQUIPE A)"})
        self.assertIn("attend SACHA", self.room.log[-1]["text"])
        out = self.hub.update(self.p["KENJI"], {"league": 1})  # (team B, all of it, before SACHA)
        self.assertEqual(self.huds(out), {"KENJI": "BONUS : TON EQUIPE GAGNE LA COURSE !", "SACHA": "COURSE : EQUIPE B 1ER AU PANTHEON",
                                          "OLGA": "COURSE : EQUIPE B 1ER AU PANTHEON"})
        self.assertIn("L'équipe B gagne", self.room.log[-1]["text"])
        out = self.hub.update(self.p["SACHA"], {"league": 1})
        self.assertEqual(self.huds(out), {"SACHA": "COURSE : TON EQUIPE FINIT 2E", "OLGA": "COURSE : TON EQUIPE FINIT 2E",
                                          "KENJI": "COURSE : EQUIPE A 2E AU PANTHEON"})
        self.assertEqual([f["name"] for f in self.room.finish], ["OLGA", "KENJI", "SACHA"])

    def test_a_new_race_starts_with_nobody_in(self):
        self.hub.race_action("RACE1", "start")
        self.hub.update(self.p["OLGA"], {"league": 1})
        self.hub.race_action("RACE1", "reset")
        self.assertEqual(self.room.finish, [])

    def test_an_episode_ends_with_each_ones_recap(self):
        self.hub.update(self.p["SACHA"], {"badges": 2})
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": team(18, 12)})
        self.hub.race_action("RACE1", "start")
        self.hub.update(self.p["SACHA"], {"badges": 3})
        self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": team(24, 15)})
        self.clock.now += self.room.race.duration
        self.hub.tick()
        recap = [e["text"] for e in self.room.log if e["kind"] == "recap" and e["player"] == "SACHA"]
        self.assertEqual(recap, ["Bilan de l'épisode 1 : 3 badges (+1), niveau max 24 (+6)"])

    def test_the_games_show_the_episodes_recap_in_its_pause(self):
        self.hub.race_action("RACE1", "start")
        self.room.note("SACHA", "💀 Ouisticram de SACHA est mort", "rule")
        self.room.note("SACHA", "💀 Ouisticram de SACHA est mort", "rule")  # (told twice: once)
        self.room.note("SACHA", "🎒 SACHA garde « Joker » pour plus tard", "wheel")  # (not worth the recap)
        self.assertNotIn("recap", self.hub._race_message(self.room, self.p["SACHA"]))  # (the episode runs)
        self.clock.now += self.room.race.duration
        out = self.hub.tick()
        recaps = {m.get("recap") for pid, m in out if pid == self.p["OLGA"].id and m["t"] == "race"}
        self.assertEqual(len(recaps), 1)
        lines = recaps.pop().split("|")
        self.assertEqual(lines[0], "OUISTICRAM DE SACHA EST MORT")
        self.assertEqual({line.split(" : ")[0] for line in lines[1:]}, {"BILAN DE SACHA", "BILAN DE OLGA", "BILAN DE KENJI"})
        self.assertIn("BILAN DE SACHA : 0 BADGE (+0) / NIVEAU MAX 0 (+0)", lines)
        self.room.note("OLGA", "⚔ OLGA bat SACHA et choisit son malus (page Joueur)", "wheel")  # (a duel in the pause: in it too)
        self.assertIn("|OLGA BAT SACHA ET CHOISIT SON MALUS (PAGE JOUEUR)|", self.hub._race_message(self.room, self.p["SACHA"])["recap"])
        self.hub.race_action("RACE1", "start")
        self.assertNotIn("recap", self.hub._race_message(self.room, self.p["SACHA"]))  # (the next episode: gone)

    def test_a_long_recap_keeps_the_bilans(self):
        self.hub.race_action("RACE1", "start")
        for i in range(30):
            self.room.note("SACHA", "💀 Pokémon %d de SACHA est mort" % i, "rule")
        self.clock.now += self.room.race.duration
        self.hub.tick()
        lines = self.hub._race_message(self.room, self.p["SACHA"])["recap"].split("|")
        self.assertEqual(len(lines), 14)
        self.assertIn("AUTRES : HISTORIQUE DE TA PAGE JOUEUR", lines[-4])
        self.assertTrue(all(line.startswith("BILAN") for line in lines[-3:]))

    def test_the_organisers_map_gets_the_episodes_timelapse_once_it_is_over(self):
        trail = lambda: self.hub.snapshot()["rooms"][0]["trail"]
        self.hub.race_action("RACE1", "start")
        start = self.clock.now
        for second, x in ((0, 10), (3, 11), (6, 12), (12, 13)):  # (a place every TRAIL_SECONDS: at 3 s, too soon)
            self.p["SACHA"].outdoor = (x, 20)
            self.clock.now = start + second
            self.hub.tick()
        self.assertEqual(trail(), [])  # (not while the episode runs)
        self.clock.now = start + self.room.race.duration
        self.hub.tick()
        end = round(self.room.race.duration)
        self.assertEqual(trail(), [[0, [["SACHA", 10, 20]]], [6, [["SACHA", 12, 20]]], [12, [["SACHA", 13, 20]]],
                                   [end, [["SACHA", 13, 20]]]])  # (OLGA and KENJI never outdoors: not in it)
        self.hub.race_action("RACE1", "start")
        self.hub.tick()
        self.assertEqual([s[0] for s in self.room.trail], [2])  # (the next episode's alone)

    def test_the_recap_can_be_switched_off(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "recap": False})
        self.hub.race_action("RACE1", "start")
        self.clock.now += self.room.race.duration
        self.room.note("SACHA", "💀 Ouisticram de SACHA est mort", "rule")
        self.hub.tick()
        self.assertEqual([e for e in self.room.log if e["kind"] == "recap"], [])
        self.assertNotIn("recap", self.hub._race_message(self.room, self.p["SACHA"]))  # (nor in the games)


if __name__ == "__main__":
    unittest.main()
