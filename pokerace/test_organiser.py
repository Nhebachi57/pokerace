"""Tests for who may open the organiser's page and run the race: python -m unittest discover pokerace"""
import unittest

import organiser

HERE = {"host": "localhost:8080"}
FRIEND = {"host": "100.64.0.7:8080"}
ACT = {"x-admin-key": "", "content-type": "application/json"}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class OrganiserTest(unittest.TestCase):
    def test_without_a_key_only_this_pc(self):
        o = organiser.Organiser()
        self.assertTrue(o.may_open("127.0.0.1", HERE))
        self.assertFalse(o.may_open("100.70.1.2", FRIEND))
        self.assertFalse(o.may_open("127.0.0.1", {"host": "evil.example"}))   # a page elsewhere, through this PC
        self.assertTrue(o.may_act("127.0.0.1", {**HERE, **ACT}))
        self.assertFalse(o.may_act("100.70.1.2", {**FRIEND, **ACT}))
        self.assertEqual(o.sign_in("100.70.1.2", b"key=anything"), ("off", None))

    def test_the_key_signs_a_browser_in_for_a_while(self):
        clock = Clock()
        o = organiser.Organiser("gym-leader", clock)
        self.assertFalse(o.may_open("100.70.1.2", FRIEND))
        self.assertEqual(o.sign_in("100.70.1.2", b"key=nope"), ("wrong", None))
        outcome, token = o.sign_in("100.70.1.2", b"key=gym-leader")
        self.assertEqual(outcome, "ok")
        browser = {**FRIEND, "cookie": "other=1; " + organiser.COOKIE + "=" + token}
        self.assertTrue(o.may_open("100.70.1.2", browser))
        self.assertTrue(o.may_act("100.70.1.2", {**browser, **ACT}))
        self.assertFalse(o.may_act("100.70.1.2", {**browser, "content-type": "text/plain", "x-admin-key": ""}))  # (a form elsewhere)
        self.assertFalse(o.may_open("100.70.1.2", {**FRIEND, "cookie": organiser.COOKIE + "=made-up"}))
        clock.now += organiser.SESSION_SECONDS
        self.assertFalse(o.may_open("100.70.1.2", browser))
        # The key itself still does, sent by the organiser's page.
        self.assertTrue(o.may_act("100.70.1.2", {**FRIEND, **ACT, "x-admin-key": "gym-leader"}))

    def test_too_many_wrong_keys_wait(self):
        clock = Clock()
        o = organiser.Organiser("gym-leader", clock)
        for _ in range(organiser.MAX_TRIES):
            self.assertEqual(o.sign_in("100.70.1.2", b"key=guess")[0], "wrong")
        self.assertEqual(o.sign_in("100.70.1.2", b"key=gym-leader")[0], "locked")  # even the right one, for now
        self.assertEqual(o.sign_in("100.70.9.9", b"key=gym-leader")[0], "ok")      # (another address)
        clock.now += organiser.LOCKOUT_SECONDS
        self.assertEqual(o.sign_in("100.70.1.2", b"key=gym-leader")[0], "ok")

    def test_the_pages_say_it_plainly(self):
        self.assertIn("réservée".encode(), organiser.closed_page())
        self.assertIn(b"&lt;b&gt;", organiser.sign_in_page("<b>"))                  # (escaped)


if __name__ == "__main__":
    unittest.main()
