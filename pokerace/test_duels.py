"""Tests for the wheel's duels: python -m unittest discover pokerace"""
import random
import unittest

import duels
import effects as fx
import race as race_mod
import rules
import server as relay
from test_effects import Clock, slot


def team(*levels):
    return [[390, level, 20, 20, 0, 0, i + 1, 16] for i, level in enumerate(levels)]


class HubDuelTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.hub = relay.Hub(clock=self.clock, rng=random.Random(3))
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI")}
        for name, levels in (("SACHA", (30, 22)), ("OLGA", (18,)), ("KENJI", (40,))):
            self.hub.update(self.p[name], {"badges": 2})
            self.hub.set_party(self.p[name], {"t": "party", "mons": team(*levels)})
        self.room = self.hub.rooms["RACE1"]
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "revenge": False})   # (the last one's revenge: its own tests)
        self.hub.race_action("RACE1", "start")
        self.hub.give("RACE1", "SACHA", slot("duel"))
        self.duel = self.room.duels[0]

    def races(self, out):
        names = {p.id: n for n, p in self.p.items()}
        return {names[pid]: (m["state"], m.get("duel")) for pid, m in out if m["t"] == "race"}

    def end_episode(self):
        self.clock.now += self.room.race.duration + 1
        return self.hub.tick()

    def test_a_duel_chosen_while_the_episode_runs_is_fought_at_its_end(self):
        duel, out = self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.assertEqual((duel["later"], duel["rival"], duel["against"]), (True, "OLGA", None))
        self.assertEqual(self.room.race.state, race_mod.RUNNING)              # the race never stops for it
        self.assertEqual(sum(1 for _, m in out if m["t"] == "effect"), 2)    # (both told: at the episode's end)
        self.assertEqual(self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start"})[1], [])  # (said once)
        out = self.end_episode()
        self.assertEqual((self.duel.against, self.duel.later), ("OLGA", False))   # on by itself, in the pause
        self.assertEqual(self.races(out), {"SACHA": ("duel", "SACHA VS OLGA"), "OLGA": ("duel", "SACHA VS OLGA"),
                                           "KENJI": ("over", "SACHA VS OLGA")})
        with self.assertRaisesRegex(race_mod.RaceError, "a duel is on"):   # the next episode waits for it
            self.hub.race_action("RACE1", "start")

    def test_the_winner_chooses_the_malus_of_a_loser_with_no_bonus_kept(self):
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.end_episode()
        _, out = self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "win", "winner": "OLGA"})
        revenge = self.room.plays.revenge
        self.assertEqual((revenge["by"], revenge["target"], revenge["why"], len(revenge["options"])), ("OLGA", "SACHA", "duel", 3))
        huds = {pid: m["hud"] for pid, m in out if m["t"] == "effect"}
        self.assertEqual(huds, {self.p["OLGA"].id: "DUEL GAGNE CONTRE SACHA", self.p["SACHA"].id: "DUEL PERDU CONTRE OLGA"})
        self.assertFalse(any(m.get("kind") == "money" for _, m in out))     # (no money at stake now)
        self.assertEqual(self.room.duels, [])
        out = self.hub._take_revenge(self.room, self.p["OLGA"], {"pick": 0})
        self.assertIn("DUEL GAGNE PAR OLGA", [m.get("src") for pid, m in out if pid == self.p["SACHA"].id and m["t"] == "effect"])  # (said in the game)
        self.assertTrue(any("Duel gagné par OLGA : malus de SACHA" in line["text"] for line in self.room.log))
        self.hub.race_action("RACE1", "start")                               # (the next episode)
        self.assertEqual(self.room.race.state, race_mod.RUNNING)

    def test_the_winner_takes_a_bonus_the_loser_kept(self):
        self.hub.give("RACE1", "SACHA", slot("joker"))                       # (a token: always kept)
        joker = self.room.plays.inventory["SACHA"][0]
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.end_episode()
        _, out = self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "win", "winner": "OLGA"})
        self.assertEqual((self.room.plays.inventory["SACHA"], self.room.plays.inventory["OLGA"]), ([], [joker]))
        self.assertIsNone(self.room.plays.revenge)
        huds = {pid: m["hud"] for pid, m in out if m["t"] == "effect"}
        self.assertEqual(huds, {self.p["OLGA"].id: "DUEL GAGNE : BONUS PRIS A SACHA", self.p["SACHA"].id: "DUEL PERDU : BONUS PRIS PAR OLGA"})
        self.assertTrue(any("OLGA bat SACHA et lui prend" in line["text"] for line in self.room.log))

    def test_a_game_that_can_takes_its_duellist_to_the_club(self):
        self.p["OLGA"].caps = {"club", "teleport"}   # (Black 2's: frontend/mp_give.h)
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        out = self.end_episode()
        effects = [(pid, m["kind"], m.get("hud", "")) for pid, m in out if m["t"] == "effect"]
        olga, sacha = self.p["OLGA"].id, self.p["SACHA"].id
        self.assertIn((olga, "club", ""), effects)
        self.assertIn((olga, "note", "DUEL CONTRE SACHA : AU CLUB WI-FI"), effects)
        self.assertIn((sacha, "note", "DUEL CONTRE OLGA : VA AU CLUB WI-FI"), effects)   # (a game that cannot: walking there)
        self.assertNotIn("club", [kind for pid, kind, _ in effects if pid == sacha])

    def test_at_the_episodes_end_the_duellists_games_play_on_at_once(self):
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        out = self.end_episode()
        names = {p.id: n for n, p in self.p.items()}
        states = [(names[pid], m["state"]) for pid, m in out if m["t"] == "race" and names[pid] in ("SACHA", "OLGA")]
        self.assertTrue(states and all(s == "duel" for _, s in states), states)   # (never held a moment first)

    def test_the_recap_waits_for_a_duellist_still_in_the_club(self):
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.end_episode()
        self.hub.update(self.p["SACHA"], {"field": 1})
        self.hub.update(self.p["OLGA"], {"field": 0})   # (still in the Club, or in its battle)
        _, out = self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "win", "winner": "OLGA"})
        self.assertEqual(self.races(out)["SACHA"], ("over", None))
        self.assertEqual(self.races(out)["OLGA"], ("duel", "FINI"))   # (plays on: the pause would freeze it in the Club)
        self.hub.update(self.p["OLGA"], {"field": 1})   # back on the field, its fade-in still to come
        self.assertEqual(self.hub._race_message(self.room, self.p["OLGA"])["state"], "duel")
        self.clock.now += relay.DUEL_BACK_SECONDS
        race = [m for pid, m in self.hub.tick() if pid == self.p["OLGA"].id and m["t"] == "race"]
        self.assertEqual([(m["state"], "recap" in m) for m in race][-1:], [("over", True)])   # then the pause, and its recap
        self.assertEqual(self.room.leaving, {})

    def fight(self):
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.end_episode()

    def test_a_no_to_the_club_s_connection_loses_the_duel(self):
        self.fight()
        out = self.hub.club_report(self.p["OLGA"], relay.check_club({"t": "club", "refused": 1}))
        self.assertEqual(self.room.duels, [])                                # settled: the page's buttons gone
        self.assertEqual((self.room.plays.revenge["by"], self.room.plays.revenge["target"]), ("SACHA", "OLGA"))
        huds = [m["hud"] for pid, m in out if pid == self.p["SACHA"].id and m["t"] == "effect"]
        self.assertIn("OLGA A DIT NON AU CLUB", huds)                        # (the winner told to leave the Club)
        self.assertTrue(any("OLGA a répondu non au Club Wi-Fi" in line["text"] for line in self.room.log))

    def test_the_club_s_result_settles_the_duel_once(self):
        self.fight()
        self.clock.now += relay.DUEL_SHORTEST_SECONDS
        self.hub.club_report(self.p["SACHA"], relay.check_club({"t": "club", "won": 0}))
        self.assertEqual(self.room.duels, [])
        self.assertEqual(self.room.plays.revenge["by"], "OLGA")
        self.assertEqual(self.hub.club_report(self.p["OLGA"], {"won": 1}), [])   # the other game's: no duel left
        self.assertTrue(any("résultat vu au Club Wi-Fi par le jeu de SACHA" in line["text"] for line in self.room.log))

    def test_a_result_too_soon_or_from_another_game_changes_nothing(self):
        self.fight()
        self.assertEqual(self.hub.club_report(self.p["OLGA"], {"won": 1}), [])   # (the duel before's, late)
        self.clock.now += relay.DUEL_SHORTEST_SECONDS
        self.assertEqual(self.hub.club_report(self.p["KENJI"], {"refused": 1}), [])  # (not a duellist)
        self.assertTrue(self.duel.fighting)                                  # the organiser's buttons still there

    def test_bad_club_reports_are_refused(self):
        for msg in ({"t": "club"}, {"t": "club", "won": 2}, {"t": "club", "won": True}, {"t": "club", "refused": 0}):
            with self.subTest(msg=msg), self.assertRaises(relay.ProtocolError):
                relay.check_club(msg)

    def test_a_duellist_never_back_from_the_club_is_forgotten_once_the_race_is_on(self):
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.end_episode()
        self.hub.update(self.p["OLGA"], {"field": 0})
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "cancel"})
        self.hub.race_action("RACE1", "start")   # (the next episode, OLGA's game still in the Club)
        self.hub.tick()
        self.assertEqual(self.room.leaving, {})
        self.end_episode()
        self.assertEqual(self.hub._race_message(self.room, self.p["OLGA"])["state"], "over")   # (held at this pause)

    def test_one_duel_an_episode(self):
        duel = slot("duel")
        self.assertEqual(self.hub._odds(self.room, self.p["KENJI"])[duel], 0)
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "cancel"})
        self.assertEqual(self.hub._odds(self.room, self.p["KENJI"])[duel], 0)   # (even once that one is over)
        self.end_episode()
        self.hub.race_action("RACE1", "start")
        self.assertGreater(self.hub._odds(self.room, self.p["KENJI"])[duel], 0)

    def test_wrong_hands_are_refused(self):
        self.hub.race_action("RACE1", "pause")                               # (paused: fought at once)
        start = {"id": self.duel.id, "action": "start"}
        for body, error in (({**start, "against": "SACHA"}, "two players"), ({**start, "against": "NOBODY"}, "no such player"),
                            ({"id": 99, "action": "start"}, "no such duel"), ({**start, "action": "win", "winner": "OLGA"}, "not started")):
            with self.subTest(body=body), self.assertRaisesRegex(race_mod.RaceError, error):
                self.hub.duel_action("RACE1", body)
        self.hub.give("RACE1", "KENJI", slot("duel"))
        self.hub.duel_action("RACE1", {**start, "against": "OLGA"})
        with self.assertRaisesRegex(race_mod.RaceError, "one duel at a time"):
            self.hub.duel_action("RACE1", {"id": self.room.duels[1].id, "action": "start", "against": "SACHA"})
        with self.assertRaisesRegex(race_mod.RaceError, "one of the duellists"):
            self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "win", "winner": "KENJI"})

    def test_cancelled_nothing_changes_hands(self):
        self.hub.race_action("RACE1", "pause")
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "KENJI"})
        _, out = self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "cancel"})
        self.assertFalse(any(m["t"] == "effect" for _, m in out))
        self.assertIsNone(self.room.plays.revenge)
        self.assertEqual(self.room.race.state, race_mod.PAUSED)

    def test_without_battle_mode_the_race_runs_on(self):
        self.hub.set_rules("RACE1", {**rules.DEFAULT, "duel_pause": False})
        _, out = self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "OLGA"})
        self.assertTrue(self.duel.fighting)
        self.assertEqual(self.room.race.state, race_mod.RUNNING)
        self.assertEqual(set(self.races(out).values()), {("running", None)})

    def test_a_duels_knock_outs_do_not_count_for_the_rules(self):
        self.hub.set_rules("RACE1", {"mode": "nuzlocke_soullink", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI"]}, "catch_up": 0,
                                     "duel_pause": False})
        self.hub.set_party(self.p["OLGA"], {"t": "party", "mons": team(30)})       # (OLGA's linked to SACHA's first)
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "start", "against": "KENJI"})
        fainted = [[390, 30, 0, 20, 0, 0, 1, 16], [390, 22, 0, 20, 0, 0, 2, 16]]
        self.assertEqual(self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": fainted}), [])  # no KO sent, no death
        self.hub.duel_action("RACE1", {"id": self.duel.id, "action": "win", "winner": "KENJI"})
        self.assertEqual(self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": team(30, 22)}), [])  # given back as they were
        self.assertEqual(self.hub.snapshot()["rooms"][0]["players"][0]["dead"], [])
        # Out of the duel, a knock-out counts again.
        out = self.hub.set_party(self.p["SACHA"], {"t": "party", "mons": [fainted[0], team(30, 22)[1]]})
        self.assertEqual([m["pid"] for _, m in out if m.get("kind") == "ko"], [1])  # OLGA's linked one

    def test_the_pages_see_the_duels(self):
        self.assertEqual(self.hub.snapshot()["rooms"][0]["duels"], [{"id": self.duel.id, "by": "SACHA", "against": None, "level": 50,
                                                                          "rival": None, "why": "", "later": False, "stake": duels.STAKE}])
        self.assertTrue(fx.effect(slot("duel"), None)["bonus"])


class WheelDuelTest(unittest.TestCase):
    def test_a_duel_from_the_first_badge_with_a_rival_who_has_one(self):
        hub = relay.Hub(rng=random.Random(3))
        a, b = (hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA"))
        room = hub.rooms["RACE1"]
        duel = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "duel")
        self.assertEqual(hub._odds(room, a)[duel], 0)       # no badge: no Wi-Fi Club yet
        hub.update(a, {"badges": 1})
        self.assertEqual(hub._odds(room, a)[duel], 0)       # nobody to duel
        hub.update(b, {"badges": 1})
        self.assertGreater(hub._odds(room, a)[duel], 0)

    def test_a_rival_without_a_badge_cannot_be_challenged(self):
        hub = relay.Hub(rng=random.Random(3))
        a, b = (hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA"))
        hub.update(a, {"badges": 1})
        hub.give("RACE1", "SACHA", slot("duel"))
        with self.assertRaisesRegex(race_mod.RaceError, "no badge"):
            hub.duel_action("RACE1", {"id": hub.rooms["RACE1"].duels[0].id, "action": "start", "against": "OLGA"})


class PlayerPageTest(unittest.TestCase):
    """A player's own page (/joueur): signed in with the race's password, they choose their duel."""

    def setUp(self):
        self.hub = relay.Hub(clock=Clock(), rng=random.Random(3))
        self.relay = relay.RelayServer(self.hub, password="pikachu")
        self.p = {n: self.hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA")}
        for p in self.p.values():
            self.hub.update(p, {"badges": 1})
            self.hub.set_party(p, {"t": "party", "mons": team(20)})

    def sign_in(self, name, password="pikachu"):
        status, answer, extra = self.relay.player_api("/player/login", {"room": "race1", "name": name.lower(), "password": password}, "100.70.1.2", {})
        cookie = extra.split("Set-Cookie: ", 1)[1].split(";")[0] if extra else ""
        return status, answer, {"cookie": cookie}

    def test_a_page_where_a_game_is_connected_signs_in_as_that_player_only(self):
        self.p["SACHA"].address = "100.70.1.2"  # (sign_in's address: SACHA's game is on that PC)
        self.assertEqual(self.relay._here("100.70.1.2"), [["RACE1", "SACHA"]])
        self.assertEqual(self.sign_in("OLGA")[:2], ("400 Bad Request", {"ok": False, "error": "not your game"}))
        self.assertEqual(self.sign_in("SACHA")[0], "200 OK")
        # A device with no game (a phone): anyone of the room, as before.
        status, answer, _ = self.relay.player_api("/player/login", {"room": "RACE1", "name": "OLGA", "password": "pikachu"}, "100.70.9.9", {})
        self.assertEqual((status, answer["name"]), ("200 OK", "OLGA"))

    def test_the_race_password_and_a_player_of_the_room(self):
        self.assertEqual(self.sign_in("SACHA", "nope")[:2], ("400 Bad Request", {"ok": False, "error": "wrong password"}))
        self.assertIn("no such player", self.sign_in("NOBODY")[1]["error"])
        status, answer, browser = self.sign_in("SACHA")
        self.assertEqual((status, answer["name"], answer["room"]), ("200 OK", "SACHA", "RACE1"))
        self.assertEqual(self.relay.players.who(browser), ("RACE1", "SACHA"))
        self.relay.player_api("/player/logout", {}, "100.70.1.2", browser)
        self.assertIsNone(self.relay.players.who(browser))

    def test_only_the_duels_winner_chooses_whom(self):
        self.hub.give("RACE1", "SACHA", slot("duel"))
        _, _, olga = self.sign_in("OLGA")
        self.assertIn("no duel of yours", self.relay.player_api("/player/duel", {"against": "SACHA"}, "100.70.1.3", olga)[1]["error"])
        self.assertEqual(self.relay.player_api("/player/duel", {"against": "OLGA"}, "100.70.1.4", {})[0], "403 Forbidden")
        _, _, sacha = self.sign_in("SACHA")
        status, answer, _ = self.relay.player_api("/player/duel", {"against": "OLGA"}, "100.70.1.2", sacha)
        self.assertEqual((status, answer["duel"]["against"]), ("200 OK", "OLGA"))
        self.assertTrue(self.hub.rooms["RACE1"].duels[0].fighting)


if __name__ == "__main__":
    unittest.main()
