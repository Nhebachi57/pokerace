"""Tests for the host's one command (host.py): python -m unittest discover pokerace"""
import tempfile
import unittest
from pathlib import Path

import host


class HostTest(unittest.TestCase):
    def test_the_secrets_are_drawn_once_then_kept(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "hote.cfg"
            first = host.load(path)
            self.assertEqual(set(first), set(host.KEYS))
            self.assertEqual(len(first["POKERACE_PASSWORD"]), 10)
            self.assertTrue(set(first["POKERACE_ADMIN_KEY"]) <= set(host.ALPHABET))
            self.assertEqual(host.load(path), first)  # (the relay and the friends' download agree)

    def test_a_password_the_host_chose_is_kept_and_the_key_added(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "hote.cfg"
            path.write_text("POKERACE_PASSWORD=pikachu\n", encoding="utf-8")
            values = host.load(path)
            self.assertEqual(values["POKERACE_PASSWORD"], "pikachu")
            self.assertEqual(host.load(path)["POKERACE_ADMIN_KEY"], values["POKERACE_ADMIN_KEY"])


if __name__ == "__main__":
    unittest.main()
