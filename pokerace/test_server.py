"""Tests for the PokeRace relay: python -m unittest discover pokerace"""
import asyncio
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import effects as fx
import games
import keep
import rules
import server as relay

EVERYONE_SEES = {**rules.DEFAULT, "visibility": "all"}  # (1v1's rivals see each other only so: rules.sees)


class PartyTest(unittest.TestCase):
    def test_the_party_is_checked_and_shown(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        hub.set_party(a, {"t": "party", "mons": [[390, 12, 30, 34, 8, 0], [396, 5, 0, 19, 0, 0]]})
        self.assertEqual(hub.snapshot()["rooms"][0]["players"][0]["party"], [[390, 12, 30, 34, 8, 0], [396, 5, 0, 19, 0, 0]])
        for mons in ([[0, 5, 1, 1, 0, 0]], [[390, 12, 30, 34, 0]], [[390, 101, 1, 1, 0, 0]], [[390, 5, 1, 1, 0, True]],
                     [[1, 1, 1, 1, 0, 0]] * 7, "x", None):
            with self.subTest(mons=mons), self.assertRaises(relay.ProtocolError):
                hub.set_party(a, {"t": "party", "mons": mons})


class OddsFileTest(unittest.TestCase):
    def test_the_organisers_odds_are_kept_across_restarts(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "wheel_odds.json"
            weights = [0] * len(fx.SLOTS)
            weights[1] = 2
            status, answer = relay.RelayServer(relay.Hub(), odds_file=path).api("/api/odds", {"weights": weights})
            self.assertEqual((status, answer["odds"]), ("200 OK", weights))
            again = relay.RelayServer(relay.Hub(), odds_file=path)
            self.assertEqual(again.hub.odds, weights)
            self.assertEqual(again.api("/api/odds", {"weights": [1]})[0], "400 Bad Request")
            again.api("/api/odds", {"reset": True})
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.odds, fx.default_odds())
            # Odds saved before the wheel's last slot came: that one as it comes.
            path.write_text(json.dumps({"wheel": weights[:-1]}), encoding="utf-8")
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.odds, weights[:-1] + fx.default_odds()[-1:])
            # The two wheels' odds of before, or a file spoilt by hand: the odds as they come.
            path.write_text('{"bonus": [1, 2], "malus": "x"}', encoding="utf-8")
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.odds, fx.default_odds())
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.odds, fx.default_odds())

    def test_the_event_tiles_have_their_own_odds(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "wheel_odds.json"
            tiles = [0] * len(fx.SLOTS)
            tiles[2] = 5
            server = relay.RelayServer(relay.Hub(), odds_file=path)
            status, answer = server.api("/api/odds", {"target": "tiles", "weights": tiles})
            self.assertEqual((status, answer["odds"]), ("200 OK", tiles))
            self.assertEqual(server.hub.odds, fx.default_odds())  # (the wheel's left as they were)
            self.assertEqual(server.hub.snapshot()["tiles"]["odds"], tiles)
            again = relay.RelayServer(relay.Hub(), odds_file=path)
            self.assertEqual((again.hub.tile_odds, again.hub.odds), (tiles, fx.default_odds()))
            again.api("/api/odds", {"target": "tiles", "reset": True})
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.tile_odds, fx.default_odds())
            # A mission's prize's, kept too; the maluses never.
            bonus = [w if fx.SLOTS[i][0] else 3 for i, w in enumerate(fx.default_odds())]
            self.assertEqual(again.api("/api/odds", {"target": "missions", "weights": bonus})[1]["odds"], fx.default_mission_odds())
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.mission_odds, fx.default_mission_odds())
            # (A file of before, the wheel's alone: the tiles' and the missions' as they come.)
            path.write_text(json.dumps({"wheel": tiles}), encoding="utf-8")
            again = relay.RelayServer(relay.Hub(), odds_file=path)
            self.assertEqual((again.hub.odds, again.hub.tile_odds, again.hub.mission_odds), (tiles, fx.default_odds(), fx.default_mission_odds()))

    def test_each_game_has_its_own_rare_pokemon(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "wheel_odds.json"
            server = relay.RelayServer(relay.Hub(), odds_file=path)
            self.assertEqual(server.hub.snapshot()["rares"], {k: games.default_rares(k) for k in games.FAMILIES})
            # (The built-in rares and the base starters of the generations each game has: Kanto to Sinnoh, to Unova.)
            self.assertEqual((len(games.default_rares("CPU")), games.default_rares("CPU")[-3:], games.default_rares("IRE")[-3:]), (24, [387, 390, 393], [495, 498, 501]))
            # Black 2 and White 2's own, from Unova, each once; the other games' left as they come.
            status, answer = server.api("/api/rares", {"game": "IRE", "species": [633, 636, 633, 610]})
            self.assertEqual((status, answer["species"]), ("200 OK", [633, 636, 610]))
            for bad in ({"game": "CPU", "species": [633]},  # (not in Platinum: n° 493 at most)
                        {"game": "CPU", "species": []}, {"game": "CPU", "species": ["133"]}, {"game": "CPU", "species": [True]},
                        {"game": "CPU", "species": list(range(1, games.MAX_RARES + 2))}, {"game": "XYZ", "species": [133]},
                        {"game": "CPU"}):
                with self.subTest(bad=bad):
                    self.assertEqual(server.api("/api/rares", bad)[0], "400 Bad Request")
            again = relay.RelayServer(relay.Hub(), odds_file=path)
            self.assertEqual((again.hub.rares_of("IRE"), again.hub.rares_of("CPU")), ([633, 636, 610], games.default_rares("CPU")))
            self.assertEqual(again.hub.odds, fx.default_odds())  # (the wheel's left as they were)
            # The wheel's rare encounter and the Migration event carry the list of the player's game.
            hub = again.hub
            b2, _ = hub.join("RACE1", "SACHA", "IRDO")
            self.assertEqual(hub._effects(b2, {"kind": "rare", "hud": "BONUS"})[-1][1]["rares"], "633|636|610")
            pl, _ = hub.join("RACE2", "OLGA", "CPUE")
            migration = hub._effects(pl, {"kind": "wildspecies", "mode": "rare", "every": 5})[-1][1]
            self.assertEqual(migration["rares"], "|".join(map(str, games.default_rares("CPU"))))
            self.assertNotIn("rares", hub._effects(pl, {"kind": "wildspecies", "mode": "any"})[-1][1])
            again.api("/api/rares", {"game": "IRE", "reset": True})
            self.assertEqual(relay.RelayServer(relay.Hub(), odds_file=path).hub.rares_of("IRE"), games.default_rares("IRE"))
            # A list spoilt by hand: that game's as it comes, the others kept.
            path.write_text(json.dumps({"rares": {"IRE": [9999], "IRB": [570, 571]}}), encoding="utf-8")
            kept = relay.RelayServer(relay.Hub(), odds_file=path).hub
            self.assertEqual((kept.rares_of("IRE"), kept.rares_of("IRB")), (games.default_rares("IRE"), [570, 571]))

    def test_a_tile_draws_on_the_tiles_odds(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        only = [0] * len(fx.SLOTS)
        heal = next(i for i in range(len(fx.SLOTS)) if fx.effect(i, None)["kind"] == "heal")
        only[heal] = 1
        hub.set_tile_odds(only)
        odds = hub._odds(hub.rooms["RACE1"], a, hub.tile_odds)
        self.assertEqual([i for i, w in enumerate(odds) if w], [heal])
        self.assertGreater(sum(1 for w in hub._odds(hub.rooms["RACE1"], a) if w), 1)  # (the wheel's: all of its slots)


class RulesFileTest(unittest.TestCase):
    def test_the_rooms_mutator_is_kept_across_restarts(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "room_rules.json"
            # (Teams may name players who have not joined yet.)
            mutator = {**rules.DEFAULT, "mode": "nuzlocke", "format": "2v2", "teams": {"A": ["SACHA", "OLGA"], "B": ["KENJI"]},
                       "speed": 1, "lean": 3, "wheel": False}

            def after_restart(code="RACE1"):
                hub = relay.RelayServer(relay.Hub(), rules_file=path).hub
                hub.join(code, "SACHA", "CPUE")
                return hub.rooms[code].rules

            status, answer = relay.RelayServer(relay.Hub(), rules_file=path).api("/api/rules", {"room": "race1", **mutator})
            self.assertEqual((status, answer["rules"]), ("200 OK", rules.check(mutator)))
            self.assertEqual(after_restart(), rules.check(mutator))
            self.assertEqual(after_restart("RACE2"), rules.check(rules.DEFAULT))
            # Wrong rules are not kept; a room emptied before its race and made again has them too.
            again = relay.RelayServer(relay.Hub(), rules_file=path)
            self.assertEqual(again.api("/api/rules", {"room": "RACE1", **mutator, "lean": 7})[0], "400 Bad Request")
            self.assertEqual(after_restart(), rules.check(mutator))
            player, _ = again.hub.join("RACE1", "SACHA", "CPUE")
            again.hub.leave(player)
            self.assertNotIn("RACE1", again.hub.rooms)
            again.hub.join("RACE1", "OLGA", "CPUE")
            self.assertEqual(again.hub.rooms["RACE1"].rules, rules.check(mutator))
            # A room's rules from before a switch came: that switch as it comes. Rules that no longer
            # pass, or a file spoilt by hand: the rules as they come, said in the relay's window.
            old = {k: v for k, v in mutator.items() if k not in rules.STRATEGY_SWITCHES}
            path.write_text(json.dumps({"rooms": {"RACE1": old, "RACE2": {**mutator, "lean": 7}, "x!": mutator}}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(after_restart(), rules.check(mutator))
                self.assertEqual(after_restart("RACE2"), rules.check(rules.DEFAULT))
            self.assertIn("room RACE2", said.getvalue())
            for spoilt in ("{not json", "[1, 2]", '{"rooms": "x"}'):
                path.write_text(spoilt, encoding="utf-8")
                with self.subTest(spoilt=spoilt), contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertEqual(after_restart(), rules.check(rules.DEFAULT))
                    self.assertIn("room_rules.json", said.getvalue())


class RoomsFileTest(unittest.TestCase):
    def test_what_json_cannot_hold_comes_back_as_it_was(self):
        value = {"mons": {1234: rules.Mon(390, 16, 0, dead=True)}, "holders": {("SACHA", 1234): "OLGA"},
                 "seen": {7, 8}, "mark": (1, 2), "__odd": [None, 1.5, "x"]}
        self.assertEqual(keep.restored(json.loads(json.dumps(keep.kept(value))), {"Mon": rules.Mon}), value)
        with self.assertRaisesRegex(ValueError, "no such class"):
            keep.restored({"__c": "Popen", "args": "x"}, {"Mon": rules.Mon})

    def test_a_reset_or_a_finish_stops_the_games_lasting_effects(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        a.caps = {"night", "clear"}  # (b: a game of before, which cannot)
        for action in ("reset", "finish"):
            _, out = hub.race_action("RACE1", action)
            self.assertEqual([pid for pid, m in out if m.get("kind") == "clear"], [a.id])
        for action in ("start", "pause"):
            _, out = hub.race_action("RACE1", action)
            self.assertFalse([m for _, m in out if m.get("kind") == "clear"])

    def test_a_game_is_kept_across_restarts_until_it_is_finished(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "rooms.json"
            now = [100.0]
            server = relay.RelayServer(relay.Hub(clock=lambda: now[0]), rooms_file=path)
            player, _ = server.hub.join("RACE1", "SACHA", "CPUE")
            server.api("/api/race", {"room": "RACE1", "action": "start"})
            now[0] += 60
            room = server.hub.rooms["RACE1"]
            room.plays.inventory["SACHA"] = [{"id": 1, "kind": "joker", "label": "Joker", "effect": {"kind": "joker"}}]
            room.plays.chests["SACHA"] = now[0] + 30
            room.plays.potato = {"holder": "SACHA", "left": 10.0, "passed": now[0]}
            room.tracker.mons["SACHA"] = {1234: rules.Mon(390, 16, 0, dead=True)}
            room.tracker.holders[("SACHA", 1234)] = "SACHA"
            room.shields.add("SACHA")
            room.events.add(3, 4)
            room.watch.give("SACHA", 12)
            room.note("SACHA", "un mot")
            server.save_rooms()

            # After a restart, on a clock of its own: the episode waits paused where it was, and
            # the rest is as it was (the chest still has its 30 s).
            later = [5.0]
            with contextlib.redirect_stdout(io.StringIO()) as said:
                again = relay.RelayServer(relay.Hub(clock=lambda: later[0]), rooms_file=path)
            self.assertIn("RACE1", said.getvalue())
            back = again.hub.rooms["RACE1"]
            self.assertEqual(back.race.snapshot(), {**room.race.snapshot(), "state": "paused"})
            for name in {f.name for f in relay.dataclasses.fields(relay.Room)} - set(relay.ROOM_NOT_KEPT) - {"empty_since"}:
                with self.subTest(name=name):
                    self.assertEqual(getattr(back, name), getattr(room, name))
            self.assertEqual(back.watch.players, room.watch.players)
            # Until its player is back, its potato and chest wait (100 s of the relay later).
            later[0] += 100
            again.hub.tick()
            self.assertEqual(back.plays.potato["holder"], "SACHA")
            again.hub.join("RACE1", "SACHA", "CPUE")
            self.assertEqual(back.plays.chests["SACHA"] - again.hub.clock(), 30)
            # Its player back, the organiser starts the episode again.
            self.assertEqual(again.api("/api/race", {"room": "RACE1", "action": "start"})[1]["race"]["ep"], 1)

            # The game finished: all of it gone but its rules, its episodes' length and its icons,
            # with its players there or not; a player leaving then takes the idle room away.
            back.rules = rules.check({**rules.DEFAULT, "mode": "nuzlocke"})
            again.api("/api/race", {"room": "RACE1", "action": "duration", "minutes": 35})
            for who in ("there", "gone"):
                if who == "gone":
                    again.hub.join("RACE1", "OLGA", "CPUE")
                    again.api("/api/race", {"room": "RACE1", "action": "start"})
                    for p in list(back.players.values()):
                        again.hub.leave(p)
                with self.subTest(who=who):
                    self.assertEqual(again.api("/api/race", {"room": "RACE1", "action": "finish"})[0], "200 OK")
                    self.assertIs(again.hub.rooms["RACE1"], back)
                    self.assertEqual((back.race.state, back.race.duration, back.plays.inventory, back.log, back.events.tiles, back.shields,
                                      back.tracker.dead("SACHA"), back.rules["mode"]), ("idle", 35 * 60, {}, [], [], set(), [], "nuzlocke"))
            again.hub.leave(again.hub.join("RACE1", "SACHA", "CPUE")[0])
            again.save_rooms()
            self.assertEqual(relay.RelayServer(relay.Hub(), rooms_file=path).hub.rooms, {})

            # A file that cannot be read is put aside, not written over, and said in the relay's window.
            for n, spoilt in enumerate(("{not json", "[1, 2]", '{"clock": 1, "rooms": [{"code": "x!"}]}'), 1):
                path.write_text(spoilt, encoding="utf-8")
                with self.subTest(spoilt=spoilt), contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertEqual(relay.RelayServer(relay.Hub(), rooms_file=path).hub.rooms, {})
                    self.assertIn("rooms.bad%d.json" % n, said.getvalue())
                    self.assertEqual((Path(d) / ("rooms.bad%d.json" % n)).read_text(encoding="utf-8"), spoilt)
                    self.assertFalse(path.exists())
            # One that cannot even be put aside (another program holding it) is never written.
            path.write_text("{not json", encoding="utf-8")
            with mock.patch.object(Path, "replace", side_effect=PermissionError("in use")), contextlib.redirect_stdout(io.StringIO()):
                stuck = relay.RelayServer(relay.Hub(), rooms_file=path)
            stuck.hub.join("RACE3", "SACHA", "CPUE")
            stuck.save_rooms()
            self.assertEqual(path.read_text(encoding="utf-8"), "{not json")


class ParseTest(unittest.TestCase):
    def test_rejects_non_json_and_long_lines(self):
        with self.assertRaises(relay.ProtocolError):
            relay.parse_line(b"hello")
        with self.assertRaises(relay.ProtocolError):
            relay.parse_line(b'{"t":"state","x":"' + b"1" * relay.MAX_LINE + b'"}')
        with self.assertRaises(relay.ProtocolError):
            relay.parse_line(b"[1,2]")

    def test_hello_is_normalised(self):
        room, name, game = relay.check_hello({"t": "hello", "v": 1, "room": "race1", "name": " sacha ", "game": "CPUE"})
        self.assertEqual((room, name, game), ("RACE1", "SACHA", "CPUE"))

    def test_hello_rejects_bad_fields(self):
        good = {"t": "hello", "v": 1, "room": "RACE1", "name": "SACHA", "game": "CPUE"}
        for key, value in [("v", 2), ("room", "a"), ("room", "R@CE"), ("name", ""), ("name", "X" * 13),
                           ("name", "<script>"), ("game", "CPU"), ("game", 5)]:
            with self.subTest(key=key, value=value), self.assertRaises(relay.ProtocolError):
                relay.check_hello({**good, key: value})

    def test_state_keeps_known_fields_in_range(self):
        state = relay.check_state({"t": "state", "map": 3, "x": 172, "z": -5, "dir": 1, "ms": 2**31 - 1, "junk": "ignored"})
        self.assertEqual(state, {"map": 3, "x": 172, "z": -5, "dir": 1, "ms": 2**31 - 1})
        # (The party's first Pokemon, who follows its player in HeartGold and SoulSilver: species and look.)
        self.assertEqual(relay.check_state({"lead": 25 | 1 << 11 | 3 << 13}), {"lead": 25 | 1 << 11 | 3 << 13})
        for key, value in [("map", -1), ("dir", 4), ("x", 1.5), ("x", True), ("fx", 2**31), ("gender", "0"), ("ms", -1),
                           ("lead", -1), ("lead", 1 << 18)]:
            with self.subTest(key=key, value=value), self.assertRaises(relay.ProtocolError):
                relay.check_state({"t": "state", key: value})


class HubTest(unittest.TestCase):
    def test_each_player_keeps_their_whole_journal(self):
        hub = relay.Hub()
        for name, game in (("SACHA", "CPUE"), ("OLGA", "CPUF"), ("IRIS", "CPUE")):
            hub.join("RACE1", name, game)
        room = hub.rooms["RACE1"]
        room.note("SACHA", "🔨 SACHA remporte « 1 × Master Ball » pour 500 P$", "wheel")
        room.note("OLGA", "OLGA sabote SACHA : Gel", "wheel")           # (named: SACHA's too)
        room.note("IRIS", "Case événement : Repousse", "event")
        room.note(relay.EVERYONE, "🎲 Événement de l'épisode 1 : Grand jour", "event")  # (everyone's)
        room.note("SACHA", "💀 Étourmi de SACHA est mort", "rule")      # (any kind: deaths, links, duels...)
        texts = lambda name: [e["text"] for e in room.history.get(name, [])]
        self.assertEqual(texts("SACHA"), ["🔨 SACHA remporte « 1 × Master Ball » pour 500 P$", "OLGA sabote SACHA : Gel",
                                          "🎲 Événement de l'épisode 1 : Grand jour", "💀 Étourmi de SACHA est mort"])
        self.assertEqual((texts("OLGA"), texts("IRIS")), (["OLGA sabote SACHA : Gel", "🎲 Événement de l'épisode 1 : Grand jour"],
                                                          ["Case événement : Repousse", "🎲 Événement de l'épisode 1 : Grand jour"]))
        self.assertEqual(room.history["IRIS"][0]["ep"], room.race.episode)
        # Far longer than the log, and kept with the room.
        for i in range(relay.HISTORY_LENGTH + 5):
            room.note("IRIS", "Roue : %d" % i, "wheel")
        self.assertEqual((len(room.history["IRIS"]), room.history["IRIS"][-1]["text"]), (relay.HISTORY_LENGTH, "Roue : %d" % (relay.HISTORY_LENGTH + 4)))
        self.assertEqual(len(room.log), relay.HISTORY_LENGTH + 10)  # (the organiser's: the whole race)
        again = relay.Hub()
        again.restore(json.loads(json.dumps(hub.saved())))
        self.assertEqual(again.rooms["RACE1"].history, room.history)

    def test_join_welcomes_and_shows_who_is_there(self):
        hub = relay.Hub()
        a, out_a = hub.join("RACE1", "SACHA", "CPUE")
        hub.set_rules("RACE1", EVERYONE_SEES)
        self.assertEqual(out_a[0], (a.id, {"t": "welcome", "id": a.id, "room": "RACE1", "max": 4}))
        self.assertEqual(out_a[1][1]["t"], "race")
        hub.update(a, {"map": 3, "x": 10, "z": 20})
        b, out_b = hub.join("RACE1", "OLGA", "CPUF")  # French Platinum joins an English one
        self.assertEqual(out_b[2], (b.id, {"t": "peer", "id": a.id, "name": "SACHA", "game": "CPUE", "colour": 0, "map": 3, "x": 10, "z": 20}))

    def test_a_game_older_than_the_newest_one_seen_is_told(self):
        hub = relay.Hub()
        old, out = hub.join("RACE1", "SACHA", "CPUE", build=1000)
        self.assertNotIn("outdated", [m["t"] for _, m in out])  # (the first one: nothing newer seen)
        new, out = hub.join("RACE1", "OLGA", "CPUE", build=2000)  # the organiser's, built later
        told = [(pid, m) for pid, m in out if m["t"] == "outdated"]
        self.assertEqual([pid for pid, _ in told], [old.id])
        self.assertIn("MISE A JOUR", told[0][1]["msg"])
        _, out = hub.join("RACE1", "KENJI", "CPUE", build=1500)
        self.assertEqual([m["t"] for pid, m in out if pid != old.id].count("outdated"), 1)
        _, out = hub.join("RACE1", "AMBRE", "CPUE")  # (a game of before says no version: not told)
        self.assertNotIn("outdated", [m["t"] for _, m in out])
        self.assertEqual(relay.check_build({"build": 2000}), 2000)
        self.assertEqual(relay.check_build({}), 0)
        for bad in (-1, True, "2000", 2**40):
            with self.subTest(bad=bad), self.assertRaises(relay.ProtocolError):
                relay.check_build({"build": bad})

    def test_a_games_preview_is_its_room_with_one_player_as_its_build_does(self):
        hub = relay.Hub()
        b2 = hub.preview("IRE")
        self.assertEqual((b2["code"], b2["preview"], b2["family"]), (relay.PREVIEW_ROOM, True, "IRE"))
        self.assertEqual([p["name"] for p in b2["players"]], [relay.PREVIEW_PLAYER])
        self.assertNotIn("teleport", b2["cant"])  # (Black 2 and White 2 teleport where Fly is allowed)
        self.assertNotIn("speed", b2["cant"])
        self.assertTrue(b2["can"]["duels"])    # (their Wi-Fi Club's duels, played on one PC on 6 November 2026)
        self.assertTrue(b2["can"]["map"])
        self.assertTrue(b2["can"]["lean"])     # (their story's progress, for the wheel's lean)
        self.assertEqual(hub.preview("CPU")["cant"], [])
        for key in games.FAMILIES:  # (the random events that change the rules: every build does them)
            self.assertNotIn("trainerup", hub.preview(key)["events_off"], key)
        bw = hub.preview("IRB")  # (Black and White: their map, the wheel's shiny)
        self.assertIn("map", bw["has"])
        self.assertTrue(bw["can"]["map"])
        self.assertNotIn("shiny", bw["cant"])
        self.assertNotIn("teleport", bw["cant"])
        self.assertEqual(hub.rooms, {})  # (nothing of it in the relay itself)
        self.assertIsNone(relay.ROOM_RE.match(relay.PREVIEW_ROOM))  # (so nothing a page sends acts on it)

    def test_update_goes_to_the_others_only(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        hub.join("OTHER", "PIERRE", "CPUE")
        hub.set_rules("RACE1", EVERYONE_SEES)
        out = hub.update(a, {"x": 1})
        self.assertEqual([pid for pid, _ in out], [b.id])
        self.assertEqual(out[0][1]["x"], 1)

    def test_a_room_the_organiser_makes_first_has_its_map(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "CPU.grid.json").write_text(json.dumps({"w": 2, "h": 1, "cells": [3, 0xFFFF]}), encoding="utf-8")
            hub = relay.Hub(grids=Path(d))
            hub.race_action("RACE1", "duration", minutes=20)       # (the organiser's page, before any game)
            room = hub.rooms["RACE1"]
            self.assertEqual((room.game, room.matrix["w"]), ("CPU", 2))
            hub.join("RACE1", "SACHA", "CPUF")                       # French Platinum still joins
        self.assertIsNone(relay.Hub().only_game())                   # (nothing known: any game may come)

    def test_room_rules(self):
        hub = relay.Hub(max_players=2)
        hub.join("RACE1", "SACHA", "CPUE")
        with self.assertRaisesRegex(relay.ProtocolError, "name taken"):
            hub.join("RACE1", "SACHA", "CPUE")
        with self.assertRaisesRegex(relay.ProtocolError, "plays CPUE"):
            hub.join("RACE1", "OLGA", "IREO")
        hub.join("RACE1", "OLGA", "CPUE")
        with self.assertRaisesRegex(relay.ProtocolError, "room full"):
            hub.join("RACE1", "PIERRE", "CPUE")

    def test_leave_tells_the_others_and_empties_the_room(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        self.assertEqual(hub.leave(a), [(b.id, {"t": "left", "id": a.id})])
        self.assertEqual(hub.leave(a), [])
        self.assertEqual(hub.leave(b), [])
        self.assertEqual(hub.rooms, {})


class ColourTest(unittest.TestCase):
    """A player's colour (their outline and name in the games, their dot on the pages) is theirs
    for the whole race, and no one else's in the room."""

    @staticmethod
    def colours(hub: relay.Hub) -> dict:
        return {p["name"]: p["colour"] for p in hub.snapshot()["rooms"][0]["players"]}

    def test_kept_across_reconnections_and_episodes(self):
        hub = relay.Hub()
        hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        hub.join("RACE1", "KENJI", "CPUE")
        self.assertEqual(self.colours(hub), {"SACHA": 0, "OLGA": 1, "KENJI": 2})
        hub.race_action("RACE1", "start")
        hub.leave(b)                                  # OLGA drops...
        hub.join("RACE1", "MIRA", "CPUE")             # ...a newcomer does not take her colour...
        b, _ = hub.join("RACE1", "OLGA", "CPUE")      # ...and she is back with it, under another id
        mine = {"SACHA": 0, "OLGA": 1, "KENJI": 2, "MIRA": 3}
        self.assertEqual(self.colours(hub), mine)
        hub.race_action("RACE1", "pause")
        hub.race_action("RACE1", "set", episode=1, left=0)  # (the episode over...)
        hub.race_action("RACE1", "start")                   # (...and the next one)
        self.assertEqual((hub.rooms["RACE1"].race.episode, self.colours(hub)), (2, mine))
        # The games draw her in it too.
        hub.set_rules("RACE1", EVERYONE_SEES)
        out = hub.update(b, {"map": 3, "x": 1, "z": 1})
        self.assertEqual({m["colour"] for _, m in out if m["t"] == "peer"}, {1})

    def test_kept_across_restarts(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "rooms.json"
            server = relay.RelayServer(relay.Hub(), rooms_file=path)
            server.hub.join("RACE1", "SACHA", "CPUE")
            server.hub.join("RACE1", "OLGA", "CPUE")
            server.api("/api/colour", {"room": "RACE1", "player": "SACHA", "colour": 3})
            server.api("/api/race", {"room": "RACE1", "action": "start"})
            server.save_rooms()
            with contextlib.redirect_stdout(io.StringIO()):
                again = relay.RelayServer(relay.Hub(), rooms_file=path)
            again.hub.join("RACE1", "OLGA", "CPUE")  # (back in the other order)
            again.hub.join("RACE1", "SACHA", "CPUE")
            self.assertEqual(self.colours(again.hub), {"SACHA": 3, "OLGA": 1})

    def test_a_new_game_frees_the_absent_players_colours(self):
        for action in ("reset", "finish"):
            with self.subTest(action=action):
                hub = relay.Hub()
                a, _ = hub.join("RACE1", "SACHA", "CPUE")
                hub.join("RACE1", "OLGA", "CPUE")
                hub.race_action("RACE1", "start")
                hub.leave(a)
                hub.race_action("RACE1", action)
                hub.join("RACE1", "KENJI", "CPUE")    # SACHA's is free again; OLGA, here, keeps hers
                hub.join("RACE1", "SACHA", "CPUE")
                self.assertEqual(self.colours(hub), {"OLGA": 1, "KENJI": 0, "SACHA": 2})

    def test_never_two_alike_in_a_room(self):
        hub = relay.Hub()
        players = {n: hub.join("RACE1", n, "CPUE")[0] for n in ("SACHA", "OLGA", "KENJI", "MIRA")}
        hub.race_action("RACE1", "start")
        hub.leave(players["SACHA"])
        hub.join("RACE1", "PIERRE", "CPUE")    # no colour left but the absent SACHA's
        hub.leave(players["OLGA"])
        hub.join("RACE1", "SACHA", "CPUE")     # back, theirs taken: the one no one here has
        self.assertEqual(self.colours(hub), {"KENJI": 2, "MIRA": 3, "PIERRE": 0, "SACHA": 1})

    def test_the_organiser_chooses_and_the_games_are_told(self):
        hub = relay.Hub()
        a, _ = hub.join("RACE1", "SACHA", "CPUE")
        b, _ = hub.join("RACE1", "OLGA", "CPUE")
        hub.set_rules("RACE1", EVERYONE_SEES)
        hub.update(a, {"map": 3, "x": 1, "z": 1})
        hub.update(b, {"map": 3, "x": 2, "z": 2})
        out = hub.set_colour("RACE1", "sacha", 1)  # OLGA's: she takes SACHA's
        self.assertEqual(self.colours(hub), {"SACHA": 1, "OLGA": 0})
        self.assertEqual(sorted((pid, m["name"], m["colour"]) for pid, m in out), sorted([(b.id, "SACHA", 1), (a.id, "OLGA", 0)]))
        hub.leave(b)
        hub.set_colour("RACE1", "SACHA", 0)        # an absent player's: theirs when back
        hub.join("RACE1", "OLGA", "CPUE")
        self.assertEqual(self.colours(hub), {"SACHA": 0, "OLGA": 1})
        for bad in (4, -1, True, "1", None):
            with self.subTest(bad=bad), self.assertRaisesRegex(relay.RaceError, "no such colour"):
                hub.set_colour("RACE1", "SACHA", bad)


class PasswordGateTest(unittest.TestCase):
    def test_no_password_lets_everyone_in(self):
        relay.PasswordGate(None).check("1.2.3.4", None)
        relay.PasswordGate("").check("1.2.3.4", "anything")

    def test_right_and_wrong_password(self):
        gate = relay.PasswordGate("sinnoh")
        gate.check("1.2.3.4", "sinnoh")
        for key in ("Sinnoh", "", None, 42):
            with self.subTest(key=key), self.assertRaisesRegex(relay.ProtocolError, "wrong password"):
                gate.check("5.6.7.8", key, now=1000.0)

    def test_an_address_that_keeps_guessing_waits(self):
        gate = relay.PasswordGate("sinnoh")
        for i in range(relay.MAX_BAD_PASSWORDS):
            with self.assertRaises(relay.ProtocolError):
                gate.check("1.2.3.4", "guess", now=1000.0 + i)
        # Even the right password waits now, but another address does not.
        with self.assertRaisesRegex(relay.ProtocolError, "too many"):
            gate.check("1.2.3.4", "sinnoh", now=1010.0)
        gate.check("9.9.9.9", "sinnoh", now=1010.0)
        # After the window the address may try again.
        gate.check("1.2.3.4", "sinnoh", now=1000.0 + relay.BAD_PASSWORD_WINDOW + 10)


class RelayTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.relay = relay.RelayServer()
        self.game, self.web = await self.relay.start("127.0.0.1", 0, 0)
        self.port = self.game.sockets[0].getsockname()[1]
        self.web_port = self.web.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.relay.clock_task.cancel()
        self.game.close()
        self.web.close()
        await self.game.wait_closed()
        await self.web.wait_closed()

    async def connect(self, name):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(json.dumps({"t": "hello", "v": 1, "room": "RACE1", "name": name, "game": "CPUE"}).encode() + b"\n")
        welcome = json.loads(await asyncio.wait_for(reader.readline(), 2))
        self.assertEqual(welcome["t"], "welcome")
        self.assertEqual(json.loads(await asyncio.wait_for(reader.readline(), 2))["t"], "race")
        return reader, writer

    async def post(self, path, body, headers=None):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.web_port)
        data = json.dumps(body).encode()
        hdrs = {"Host": f"127.0.0.1:{self.web_port}", "Content-Type": "application/json", "Content-Length": str(len(data)),
                "X-Admin-Key": ""}
        hdrs.update(headers or {})
        head = "".join(f"{k}: {v}\r\n" for k, v in hdrs.items() if v is not None)
        writer.write(f"POST {path} HTTP/1.1\r\n{head}\r\n".encode() + data)
        response = await asyncio.wait_for(reader.read(), 2)
        writer.close()
        status = int(response.split(b" ", 2)[1])
        return status, json.loads(response.split(b"\r\n\r\n", 1)[1])

    async def test_organiser_runs_the_race_from_this_pc(self):
        ra, wa = await self.connect("SACHA")
        status, answer = await self.post("/api/race", {"room": "race1", "action": "start"})
        self.assertEqual((status, answer["race"]["state"], answer["race"]["ep"]), (200, "running", 1))
        told = json.loads(await asyncio.wait_for(ra.readline(), 2))
        self.assertEqual((told["t"], told["state"]), ("race", "running"))
        status, answer = await self.post("/api/race", {"room": "RACE1", "action": "start"})
        self.assertEqual((status, answer["error"]), (400, "the episode is already running"))
        wa.close()

    async def test_organiser_requests_that_are_refused(self):
        # A page elsewhere (another Host), no X-Admin-Key header, a form instead of JSON.
        for headers in ({"Host": "evil.example:8080"}, {"X-Admin-Key": None}, {"Content-Type": "text/plain"}):
            with self.subTest(headers=headers):
                status, answer = await self.post("/api/race", {"room": "RACE1", "action": "start"}, headers)
                self.assertEqual(status, 403)
        # With an organiser key, only that key will do.
        self.relay.organiser.key = "gym-leader"
        status, _ = await self.post("/api/race", {"room": "RACE1", "action": "start"}, {"X-Admin-Key": "nope"})
        self.assertEqual(status, 403)
        status, answer = await self.post("/api/race", {"room": "RACE1", "action": "start"},
                                         {"X-Admin-Key": "gym-leader", "Host": "my.server:8080"})
        self.assertEqual((status, answer["race"]["state"]), (200, "running"))
        # The rare Pokemon too: the organiser's alone.
        for key in ("nope", None):
            status, _ = await self.post("/api/rares", {"game": "CPU", "species": [1]}, {"X-Admin-Key": key})
            self.assertEqual(status, 403)
        self.assertEqual(self.relay.hub.rares_of("CPU"), games.default_rares("CPU"))
        status, answer = await self.post("/api/rares", {"game": "CPU", "species": [1]}, {"X-Admin-Key": "gym-leader"})
        self.assertEqual((status, answer["species"]), (200, [1]))

    async def get(self, method, path, body=b"", headers=None):
        """A browser's request: (status, its headers in lower case, body)."""
        reader, writer = await asyncio.open_connection("127.0.0.1", self.web_port)
        hdrs = {"Host": f"127.0.0.1:{self.web_port}", "Content-Length": str(len(body)), **(headers or {})}
        writer.write(f"{method} {path} HTTP/1.1\r\n".encode() + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()).encode() + b"\r\n" + body)
        response = await asyncio.wait_for(reader.read(), 2)
        writer.close()
        head, _, content = response.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        return int(lines[0].split()[1]), {k.lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:])}, content

    async def test_a_players_page_and_its_requests(self):
        status, _, page = await self.get("GET", "/joueur")
        self.assertEqual(status, 200)
        self.assertIn(b"/race.js", page)
        self.assertEqual((await self.get("GET", "/race.js"))[0], 200)
        self.assertEqual(json.loads((await self.get("GET", "/player/me"))[2]), {"ok": True})  # (nobody signed in)
        # A form from another site: no header of the page's own, no JSON.
        status, _, _ = await self.get("POST", "/player/login", b'{"room":"RACE1","name":"SACHA"}', {"Content-Type": "application/json"})
        self.assertEqual(status, 400)

    async def test_a_players_page_sets_their_games_music(self):
        ra, wa = await self.connect("SACHA")
        try:
            friend = {"Host": "100.64.0.7:8080", "Content-Type": "application/json", "X-Pokerace-Player": "1"}
            ask = lambda body, who: self.get("POST", "/player/music", json.dumps(body).encode(), who)
            self.assertEqual((await ask({"normal": 1, "off": 0, "volume": 50}, friend))[0], 403)  # not signed in
            _, head, _ = await self.get("POST", "/player/login", b'{"room":"RACE1","name":"SACHA"}', friend)
            page = {**friend, "Cookie": head["set-cookie"].split(";")[0]}
            me = lambda: self.get("GET", "/player/me", headers={"Host": friend["Host"], "Cookie": page["Cookie"]})
            # A game of before, which never says its music: nothing to set.
            status, _, raw = await ask({"normal": 1, "off": 0, "volume": 50}, page)
            self.assertEqual((status, json.loads(raw)["error"]), (400, "your game does not say its music: update it"))
            self.assertIsNone(json.loads((await me())[2])["music"])
            wa.write(b'{"t":"music","normal":1,"off":0,"volume":100}\n')
            await wa.drain()
            for _ in range(40):
                music = json.loads((await me())[2])["music"]
                if music:
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(music, {"normal": 1, "off": 0, "volume": 100})
            # A game of now says its song too: the page gets it with its time by the relay's clock.
            wa.write(b'{"t":"music","normal":1,"off":0,"volume":100,"song":"SEQ_ROAD_D_D","state":"playing"}\n')
            await wa.drain()
            for _ in range(40):
                music = json.loads((await me())[2])["music"]
                if "song" in music:
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(music, {"normal": 1, "off": 0, "volume": 100, "song": "SEQ_ROAD_D_D", "state": "playing",
                                     "system_mute": 0, "elapsed": 0})
            # ...and whether Windows' volume mixer has it muted.
            wa.write(b'{"t":"music","normal":1,"off":0,"volume":100,"song":"SEQ_ROAD_D_D","state":"playing","system_mute":1}\n')
            await wa.drain()
            for _ in range(40):
                music = json.loads((await me())[2])["music"]
                if music["system_mute"]:
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(music["system_mute"], 1)
            # The page's request goes to the game, as it is.
            self.assertEqual((await ask({"normal": 0, "off": 1, "volume": 40}, page))[0], 200)
            while (line := json.loads(await asyncio.wait_for(ra.readline(), 2)))["t"] != "music":
                pass
            self.assertEqual(line, {"t": "music", "normal": 0, "off": 1, "volume": 40})
            for bad in ({"normal": 2, "off": 0, "volume": 40}, {"normal": 0, "off": 0, "volume": 101},
                        {"normal": True, "off": 0, "volume": 40}, {"off": 0, "volume": 40}):
                with self.subTest(bad=bad):
                    status, _, raw = await ask(bad, page)
                    self.assertEqual((status, json.loads(raw)["error"]), (400, "bad music"))
            # (A song's name goes into the page as it is: only the archive's symbols.)
            wa.write(b'{"t":"music","normal":1,"off":0,"volume":100,"song":"<b>","state":"playing"}\n')
            await wa.drain()
            while (line := json.loads(await asyncio.wait_for(ra.readline(), 2)))["t"] != "error":
                pass
            self.assertEqual(line["msg"], "bad music")
        finally:
            wa.close()

    async def test_a_games_view_gets_its_preview(self):
        state = json.loads((await self.get("GET", "/state?jeu=IPK"))[2])
        self.assertEqual((state["preview"]["family"], state["preview"]["code"]), ("IPK", relay.PREVIEW_ROOM))
        self.assertNotIn("preview", json.loads((await self.get("GET", "/state"))[2]))
        self.assertNotIn("preview", json.loads((await self.get("GET", "/state?jeu=XYZ"))[2]))

    async def test_only_the_organiser_is_sent_the_tiles(self):
        ra, wa = await self.connect("SACHA")
        self.relay.hub.events_action("RACE1", "add", {"x": 40, "z": 40})
        room = self.relay.hub.rooms["RACE1"]
        room.race.start()
        room.race.state, room.trail = relay.race_mod.OVER, [[1, 0, [["SACHA", 40, 41]]]]  # (an episode's timelapse: the organiser's too)
        friend = {"Host": "100.64.0.7:8080"}
        tiles = lambda raw: [(r["events"], r.get("events_hidden"), len(r["trail"])) for r in json.loads(raw)["rooms"]]
        self.assertEqual(tiles((await self.get("GET", "/state", headers=friend))[2]), [([], True, 0)])  # signed out, or a friend's
        status, head, _ = await self.get("POST", "/player/login", b'{"room":"RACE1","name":"SACHA"}',
                                         {**friend, "Content-Type": "application/json", "X-Pokerace-Player": "1"})
        self.assertEqual(status, 200)
        player = {**friend, "Cookie": head["set-cookie"].split(";")[0]}
        self.assertEqual(tiles((await self.get("GET", "/state", headers=player))[2]), [([], True, 0)])
        here = {"Cookie": player["Cookie"]}                                       # (the organiser, signed in too)
        mine = tiles((await self.get("GET", "/state", headers=here))[2])[0]
        self.assertEqual((len(mine[0]), mine[2]), (1, 1))
        wa.close()

    async def test_a_secret_mission_and_the_history_are_their_players_alone(self):
        games = [(await self.connect(name))[1] for name in ("SACHA", "REGIS")]
        try:  # (the relay's teardown waits for the games to leave, so they leave even when it fails)
            room = self.relay.hub.rooms["RACE1"]
            for name in ("SACHA", "REGIS"):
                room.plays.missions[name] = {"kind": "cash", "text": "Mission de " + name, "episode": room.race.episode, "done": False}
                room.note(name, "Roue : 1 × Master Ball", "wheel")
            friend = {"Host": "100.64.0.7:8080"}
            missions = lambda raw: sorted(json.loads(raw)["rooms"][0]["plays"]["missions"])
            history = lambda raw: sorted(json.loads(raw)["rooms"][0]["history"])
            raw = (await self.get("GET", "/state", headers=friend))[2]
            self.assertEqual((missions(raw), history(raw)), ([], []))  # a spectator: none
            status, head, _ = await self.get("POST", "/player/login", b'{"room":"RACE1","name":"SACHA"}',
                                             {**friend, "Content-Type": "application/json", "X-Pokerace-Player": "1"})
            self.assertEqual(status, 200)
            player = {**friend, "Cookie": head["set-cookie"].split(";")[0]}
            raw = (await self.get("GET", "/state", headers=player))[2]
            self.assertEqual((missions(raw), history(raw)), (["SACHA"], ["SACHA"]))
            self.assertEqual(json.loads(raw)["rooms"][0]["log"], [])  # (everyone's lines: the organiser's alone)
            self.assertEqual((await self.get("GET", "/journal?room=RACE1", headers=player))[0], 403)
            raw = (await self.get("GET", "/state"))[2]
            self.assertEqual((missions(raw), history(raw)), (["REGIS", "SACHA"], []))  # (the organiser: not a player here)
            status, _, raw = await self.get("GET", "/journal?room=RACE1")
            self.assertEqual((status, [e["text"] for e in json.loads(raw)["log"]][-2:]), (200, ["Roue : 1 × Master Ball"] * 2))
        finally:
            for writer in games:
                writer.close()

    async def test_a_soullink_players_page_gets_their_teammates_journal_too(self):
        games = [(await self.connect(name))[1] for name in ("SACHA", "REGIS", "IRIS")]
        try:
            self.relay.hub.set_rules("RACE1", {**relay.rules_mod.DEFAULT, "mode": "nuzlocke_soullink", "format": "2v2",
                                               "teams": {"A": ["SACHA", "REGIS"], "B": ["IRIS"]}})
            room = self.relay.hub.rooms["RACE1"]
            for name in ("SACHA", "REGIS", "IRIS"):
                room.note(name, "💀 Pokémon de %s mort" % name, "rule")
            room.note(relay.EVERYONE, "🎲 Événement de l'épisode 1 : Soldes", "event")
            room.note("IRIS", "🏆 IRIS entre au Panthéon : vainqueur de la course !", "finish", everyone=True)
            friend = {"Host": "100.64.0.7:8080"}
            status, head, _ = await self.get("POST", "/player/login", b'{"room":"RACE1","name":"SACHA"}',
                                             {**friend, "Content-Type": "application/json", "X-Pokerace-Player": "1"})
            self.assertEqual(status, 200)
            raw = (await self.get("GET", "/state", headers={**friend, "Cookie": head["set-cookie"].split(";")[0]}))[2]
            self.assertEqual(sorted(json.loads(raw)["rooms"][0]["history"]), ["REGIS", "SACHA"])  # (not IRIS, a rival)
            history = json.loads(raw)["rooms"][0]["history"]
            texts = [e["text"] for e in history["SACHA"]]
            # (Their own, the lines for everyone, an arrival; never a rival's own line.)
            self.assertEqual(texts, ["💀 Pokémon de SACHA mort", "🎲 Événement de l'épisode 1 : Soldes",
                                     "🏆 IRIS entre au Panthéon : vainqueur de la course !"])
            self.assertIn("💀 Pokémon de REGIS mort", [e["text"] for e in history["REGIS"]])
        finally:
            for writer in games:
                writer.close()

    async def test_play_outside_the_race_is_the_organisers_to_see(self):
        ra, wa = await self.connect("SACHA")
        self.relay.hub.rooms["RACE1"].watch.players["SACHA"] = relay.playtime.Played(extra=600)
        watch = lambda raw: [p.get("watch") for p in json.loads(raw)["rooms"][0]["players"]]
        self.assertEqual(watch((await self.get("GET", "/state"))[2]), [{"offrace": 600}])  # the relay's PC
        self.assertEqual(watch((await self.get("GET", "/state", headers={"Host": "100.64.0.7:8080"}))[2]), [None])
        wa.close()

    async def test_the_menu_learns_who_may_open_the_organisers_page(self):
        self.assertEqual(json.loads((await self.get("GET", "/whoami"))[2]), {"organiser": True, "player": False})  # the relay's PC
        friend = {"Host": "100.64.0.7:8080"}
        self.assertEqual(json.loads((await self.get("GET", "/whoami", headers=friend))[2]), {"organiser": False, "player": False})

    async def test_a_signed_in_player_is_sent_to_their_own_page(self):
        ra, wa = await self.connect("SACHA")
        friend = {"Host": "100.64.0.7:8080"}
        status, head, _ = await self.get("GET", "/", headers=friend)               # no spectators' page: the players'
        self.assertEqual((status, head["location"]), (303, "/joueur"))
        status, head, _ = await self.get("GET", "/?jeu=IPK")                         # the organiser, on the relay's PC
        self.assertEqual((status, head["location"]), (303, "/admin?jeu=IPK"))
        _, head, _ = await self.get("POST", "/player/login", b'{"room":"RACE1","name":"SACHA"}',
                                    {**friend, "Content-Type": "application/json", "X-Pokerace-Player": "1"})
        player = {**friend, "Cookie": head["set-cookie"].split(";")[0]}
        status, head, _ = await self.get("GET", "/", headers=player)
        self.assertEqual((status, head["location"]), (303, "/joueur"))
        self.assertEqual(json.loads((await self.get("GET", "/whoami", headers=player))[2]), {"organiser": False, "player": True})
        # The organiser playing too (the relay's PC, signed in as a player): their player's page.
        organiser_player = {"Cookie": player["Cookie"]}
        status, head, _ = await self.get("GET", "/", headers=organiser_player)
        self.assertEqual((status, head["location"]), (303, "/joueur"))
        self.assertEqual(json.loads((await self.get("GET", "/whoami", headers=organiser_player))[2]), {"organiser": True, "player": True})
        self.assertEqual((await self.get("GET", "/admin", headers=organiser_player))[0], 200)  # (their organiser's page stays)
        await self.get("POST", "/player/logout", b"{}", {"Content-Type": "application/json", "X-Pokerace-Player": "1", **organiser_player})
        status, head, _ = await self.get("GET", "/", headers=organiser_player)       # signed out: the organiser's page
        self.assertEqual((status, head["location"]), (303, "/admin"))
        wa.close()

    async def test_the_organisers_page_is_theirs_only(self):
        elsewhere = {"Host": "100.64.0.7:8080"}                     # a friend's browser, over Tailscale
        self.assertEqual((await self.get("GET", "/admin"))[0], 200)       # the relay's own PC
        status, _, page = await self.get("GET", "/admin", headers=elsewhere)
        self.assertEqual(status, 403)
        self.assertNotIn(b"Mutateur", page)
        # With an organiser key: the key asked for, then a session for that browser.
        self.relay.organiser.key = "gym-leader"
        status, _, page = await self.get("GET", "/admin", headers=elsewhere)
        self.assertEqual(status, 200)
        self.assertIn(b'action="/admin/login"', page)
        status, _, _ = await self.get("POST", "/admin/login", b"key=nope", elsewhere)
        self.assertEqual(status, 403)
        status, head, _ = await self.get("POST", "/admin/login", b"key=gym-leader", elsewhere)
        self.assertEqual((status, head["location"]), (303, "/admin"))
        self.assertIn("HttpOnly", head["set-cookie"])
        signed_in = {**elsewhere, "Cookie": head["set-cookie"].split(";")[0]}
        status, _, page = await self.get("GET", "/admin", headers=signed_in)
        self.assertEqual(status, 200)
        self.assertIn(b"Mutateur", page)
        status, answer = await self.post("/api/race", {"room": "RACE1", "action": "start"}, signed_in)  # (X-Admin-Key "")
        self.assertEqual((status, answer["race"]["state"]), (200, "running"))

    async def test_two_games_see_each_other(self):
        ra, wa = await self.connect("SACHA")
        rb, wb = await self.connect("OLGA")
        self.assertEqual((await self.post("/api/rules", {"room": "RACE1", **EVERYONE_SEES}))[0], 200)
        wa.write(b'{"t":"state","map":3,"x":172,"z":826,"dir":1}\n')
        peer = json.loads(await asyncio.wait_for(rb.readline(), 2))
        self.assertEqual((peer["t"], peer["name"], peer["x"], peer["z"]), ("peer", "SACHA", 172, 826))
        wa.write(b'{"t":"bye"}\n')
        left = json.loads(await asyncio.wait_for(rb.readline(), 2))
        self.assertEqual(left, {"t": "left", "id": peer["id"]})
        for w in (wa, wb):
            w.close()

    async def test_bad_message_closes_with_an_error(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b'{"t":"state","x":1}\n')
        err = json.loads(await asyncio.wait_for(reader.readline(), 2))
        self.assertEqual(err, {"t": "error", "msg": "say hello first"})
        self.assertEqual(await asyncio.wait_for(reader.read(), 2), b"")
        writer.close()

    async def test_a_link_lost_without_closing_is_a_player_leaving(self):
        # (Windows' error 121 when a friend's Tailscale drops: an OSError, not a ConnectionError.)
        class Writer:
            def get_extra_info(self, key):
                return ("100.64.0.8", 5000) if key == "peername" else None
            def write(self, data): pass
            def is_closing(self): return False
            async def drain(self): pass
            def close(self): pass
        reader = asyncio.StreamReader()
        reader.feed_data(b'{"t":"hello","v":1,"room":"RACE1","name":"SACHA","game":"CPUE"}\n')
        task = asyncio.create_task(self.relay.handle_game(reader, Writer()))
        for _ in range(50):
            if self.relay.writers:
                break
            await asyncio.sleep(0.01)
        reader.set_exception(OSError(121, "Le délai de temporisation de sémaphore a expiré"))
        await asyncio.wait_for(task, 2)  # (raised before: the asyncio "Unhandled exception" in the relay's window)
        self.assertEqual((self.relay.writers, self.relay.connections), ({}, 0))

    async def test_password_is_asked_when_set(self):
        self.relay.gate = relay.PasswordGate("sinnoh")
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b'{"t":"hello","v":1,"room":"RACE1","name":"SACHA","game":"CPUE"}\n')
        self.assertEqual(json.loads(await asyncio.wait_for(reader.readline(), 2))["msg"], "wrong password")
        writer.close()
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b'{"t":"hello","v":1,"room":"RACE1","name":"SACHA","game":"CPUE","key":"sinnoh"}\n')
        self.assertEqual(json.loads(await asyncio.wait_for(reader.readline(), 2))["t"], "welcome")
        writer.close()

    async def test_race_page_state(self):
        _, w = await self.connect("SACHA")
        reader, writer = await asyncio.open_connection("127.0.0.1", self.web_port)
        writer.write(b"GET /state HTTP/1.1\r\nHost: x\r\n\r\n")
        response = await asyncio.wait_for(reader.read(), 2)
        body = json.loads(response.split(b"\r\n\r\n", 1)[1])
        self.assertEqual(body["rooms"][0]["players"][0]["name"], "SACHA")
        writer.close()
        w.close()


    async def test_pokemon_icons_are_served(self):
        # (The teams' icons, web/race.js: maps/<GAME>.icons.png, drawn by icons.draw.)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(relay, "OFFICIAL_DIR", Path(d)):
            (Path(d) / "IRE.icons.png").write_bytes(b"\x89PNG")
            reader, writer = await asyncio.open_connection("127.0.0.1", self.web_port)
            writer.write(b"GET /maps/IRE.icons.png HTTP/1.1\r\nHost: x\r\n\r\n")
            response = await asyncio.wait_for(reader.read(), 2)
            writer.close()
        self.assertIn(b"200 OK", response.split(b"\r\n", 1)[0])
        self.assertTrue(response.endswith(b"\x89PNG"))

if __name__ == "__main__":
    unittest.main()
