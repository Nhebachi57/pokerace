"""Tests for the friends' download: python -m unittest discover pokerace"""
import socket
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import friends


class FriendsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.dist = Path(self.dir.name) / "pokemon-ds-wide"
        # A game's folder as it is once played in: the program, and what must never be sent.
        for name in ("Pokemon DS Launcher.exe", "SDL2.dll", "LICENSE.txt", "LICENSE-SDL2.txt", "README.txt",
                     "data/funcs/CPUE.txt", "data/funcs/IREO.txt", "data/funcs/notes.md",
                     "roms/Pokemon - Platinum Version (USA).nds", "saves/platinum.sav", "saves/firmware.bin",
                     "game.log", "settings.cfg", "last-game.txt", "pokerace.cfg"):
            path = self.dist / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
        self.out = Path(self.dir.name) / "out" / "amis.zip"

    def test_the_download_has_the_game_and_no_rom_save_or_log(self):
        names = friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret")
        self.assertEqual(set(names), {
            "pokemon-ds-wide/", "pokemon-ds-wide/roms/", "pokemon-ds-wide/data/", "pokemon-ds-wide/data/funcs/",
            "pokemon-ds-wide/Pokemon DS Launcher.exe", "pokemon-ds-wide/SDL2.dll", "pokemon-ds-wide/LICENSE.txt",
            "pokemon-ds-wide/LICENSE-SDL2.txt", "pokemon-ds-wide/README.txt", "pokemon-ds-wide/data/funcs/CPUE.txt",
            "pokemon-ds-wide/data/funcs/IREO.txt", "pokemon-ds-wide/pokerace.cfg", "pokemon-ds-wide/LISEZ-MOI-POKERACE.txt",
            "pokemon-ds-wide/GUIDE-DUELS.txt"})
        with zipfile.ZipFile(self.out) as z:
            cfg = z.read("pokemon-ds-wide/pokerace.cfg").decode("utf-8")
            guide = z.read("pokemon-ds-wide/LISEZ-MOI-POKERACE.txt").decode("utf-8")
        lines = [line for line in cfg.splitlines() if line and not line.startswith("#")]
        self.assertEqual(lines, ["server=100.101.102.103:4747", "room=RACE1", "name=JOUEUR", "password=secret"])
        self.assertIn("http://100.101.102.103:8080/", guide)
        self.assertNotIn("secret", guide)

    def test_the_update_is_the_download_but_the_player_s_config(self):
        names = friends.build_update(self.dist, self.out, "100.101.102.103:4747", "RACE1", "IRE")
        self.assertEqual(set(names), {
            "pokemon-ds-wide/Pokemon DS Launcher.exe", "pokemon-ds-wide/SDL2.dll", "pokemon-ds-wide/LICENSE.txt",
            "pokemon-ds-wide/LICENSE-SDL2.txt", "pokemon-ds-wide/README.txt", "pokemon-ds-wide/data/funcs/CPUE.txt",
            "pokemon-ds-wide/data/funcs/IREO.txt", "pokemon-ds-wide/LISEZ-MOI-POKERACE.txt",
            "pokemon-ds-wide/GUIDE-DUELS.txt"})
        with zipfile.ZipFile(self.out) as z:
            self.assertIn("Blanc 2", z.read("pokemon-ds-wide/LISEZ-MOI-POKERACE.txt").decode("utf-8"))

    def test_the_walking_pokemon_pack_goes_with_the_game_and_the_patched_rom_does_not(self):
        for name in ("roms/followers/followers.bin", "roms/followers/Following Black 2.nds"):
            (self.dist / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dist / name).write_bytes(b"x")
        pack = "pokemon-ds-wide/roms/followers/followers.bin"
        self.assertIn(pack, friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret"))
        names = friends.build_update(self.dist, self.out, "100.101.102.103:4747", "RACE1", "IRE")
        self.assertIn(pack, names)
        self.assertFalse([n for n in names if n.endswith(".nds")])

    def test_the_guides_follow_the_race_s_game(self):
        friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret", "IPK")
        with zipfile.ZipFile(self.out) as z:
            guide = z.read("pokemon-ds-wide/LISEZ-MOI-POKERACE.txt").decode("utf-8")
            duels = z.read("pokemon-ds-wide/GUIDE-DUELS.txt").decode("utf-8")
        self.assertIn("Argent SoulSilver", guide)
        self.assertIn("Red au sommet du Mont Argenté", guide)
        self.assertIn("étage d'un Centre Pokémon", duels)
        for text in (guide, duels):
            self.assertNotIn("Charbourg", text)
            self.assertNotIn("Platine", text)
            self.assertNotIn("{", text)  # (no placeholder left)

    def test_every_pair_of_games_has_its_guides(self):
        import games
        self.assertEqual(set(friends.GAMES), set(games.FAMILIES))
        words = {"IRB": ("Noir ou Blanc", "Ghetis", "Ogoesse", "Oryse", "Flat Battle"),
                 "IRE": ("Noir 2 ou Blanc 2", "Panthéon", "Pavonnay", "Flat Battle")}
        for game, said in words.items():
            friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret", game)
            with zipfile.ZipFile(self.out) as z:
                text = z.read("pokemon-ds-wide/LISEZ-MOI-POKERACE.txt").decode("utf-8") + \
                       z.read("pokemon-ds-wide/GUIDE-DUELS.txt").decode("utf-8")
            for word in said:
                self.assertIn(word, text, game)
            for gen4 in ("Level 50", "Seeking participants", "Charbourg", "Platine", "{"):
                self.assertNotIn(gen4, text, game)

    def test_only_black_2_and_white_2_s_guide_leaves_the_friend_codes_to_the_game(self):
        for game in friends.GAMES:
            duels = friends.duel_guide("100.101.102.103:4747", game)
            auto = game == "IRE"
            self.assertEqual("s'écrivent tout seuls dans ton Pal Pad" in duels, auto, game)
            self.assertEqual("vos deux jeux vous amènent tout seuls au Club Wi-Fi" in duels, auto, game)
            self.assertEqual("Envoie-le dans le groupe" in duels, not auto, game)
            self.assertIn("« SINGLE, REGLE LEVEL 50", duels)  # (the relay's own words, server.py)
            self.assertNotIn("{", duels)

    def test_one_download_for_every_game_has_each_pair_s_guides(self):
        names = friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret", friends.ALL)
        with zipfile.ZipFile(self.out) as z:
            for game, tag in friends.GUIDE_TAGS.items():
                guide = z.read(f"pokemon-ds-wide/LISEZ-MOI-POKERACE-{tag}.txt").decode("utf-8")
                duels = z.read(f"pokemon-ds-wide/GUIDE-DUELS-{tag}.txt").decode("utf-8")
                self.assertIn(friends.GAMES[game]["rom"], guide)
                self.assertIn(f"« GUIDE-DUELS-{tag}.txt »", guide)  # (its own duels' guide, by name)
                self.assertNotIn("{", guide + duels)
        self.assertEqual(set(friends.GUIDE_TAGS), set(friends.GAMES))
        self.assertNotIn("pokemon-ds-wide/LISEZ-MOI-POKERACE.txt", names)
        self.assertFalse([n for n in names if n.endswith((".nds", ".sav", ".log"))])

    def test_the_guides_give_the_tailscale_invite_when_there_is_one(self):
        friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret", friends.ALL,
                      "https://login.example/invite/abc")
        with zipfile.ZipFile(self.out) as z:
            guide = z.read("pokemon-ds-wide/LISEZ-MOI-POKERACE-HGSS.txt").decode("utf-8")
        self.assertIn("https://login.example/invite/abc", guide)
        self.assertIn("lien de partage que l'organisateur", friends.guide("100.101.102.103:4747", "RACE1"))

    def test_no_game_built_no_download(self):
        (self.dist / "Pokemon DS Launcher.exe").unlink()
        with self.assertRaises(SystemExit):
            friends.build(self.dist, self.out, "100.101.102.103:4747", "RACE1", "secret")
        self.assertFalse(self.out.exists())

    def test_only_tailscale_addresses_are_kept(self):
        infos = [(socket.AF_INET, 0, 0, "", (a, 0)) for a in ("192.168.1.20", "100.101.102.103", "100.64.0.1", "10.0.0.2")]
        with mock.patch("socket.getaddrinfo", return_value=infos):
            self.assertEqual(friends.tailscale_addresses(), ["100.101.102.103", "100.64.0.1"])
        # Not among the cards' addresses: Tailscale's own command says it (or nothing, logged out).
        exe = Path(self.dir.name) / "tailscale.exe"
        exe.write_bytes(b"x")
        said = mock.Mock(stdout="100.70.1.2\n")
        with mock.patch("socket.getaddrinfo", side_effect=OSError), mock.patch("shutil.which", return_value=None), \
                mock.patch.object(friends, "TAILSCALE_EXE", str(exe)), mock.patch("subprocess.run", return_value=said):
            self.assertEqual(friends.tailscale_addresses(), ["100.70.1.2"])
            said.stdout = "no current Tailscale IPs; state: NeedsLogin\n"
            self.assertEqual(friends.tailscale_addresses(), [])


if __name__ == "__main__":
    unittest.main()
