"""Who may open the organiser's page (/admin) and run the race: the relay's own PC only, or, with
an organiser key (POKERACE_ADMIN_KEY), a browser elsewhere once the key is typed in there (a session
cookie, kept in memory: a restart of the relay asks for it again).

Every request that runs the race also needs the X-Admin-Key header and a JSON body: a page from
another site cannot send them without the browser asking first, and this relay never says yes.
"""
from __future__ import annotations

import hmac
import html
import secrets
import time
from urllib.parse import parse_qs

LOCAL_IPS = ("127.0.0.1", "::1")
LOCAL_HOSTS = ("127.0.0.1", "::1", "localhost")
COOKIE = "pokerace_admin"
SESSION_SECONDS = 7 * 24 * 3600
MAX_TRIES, LOCKOUT_SECONDS = 5, 15 * 60   # wrong keys from one address, then a wait


def this_pc(peer_ip: str, headers: dict) -> bool:
    """A request from the relay's own PC, through a Host that is the PC itself (so that a web page
    elsewhere cannot use the organiser's browser to reach it)."""
    host = headers.get("host", "").rsplit(":", 1)[0].strip("[]")
    return peer_ip in LOCAL_IPS and host in LOCAL_HOSTS


def cookie(headers: dict, name: str) -> str | None:
    for part in headers.get("cookie", "").split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return None


class Organiser:
    def __init__(self, key: str | None = None, clock=time.monotonic):
        self.key = key or None
        self.clock = clock
        self.sessions: dict[str, float] = {}      # token -> until
        self.failures: dict[str, list[float]] = {}  # address -> when its wrong keys came

    def signed_in(self, headers: dict) -> bool:
        until = self.sessions.get(cookie(headers, COOKIE) or "")
        return until is not None and until > self.clock()

    def may_open(self, peer_ip: str, headers: dict) -> bool:
        """The organiser's page: on the relay's PC, or signed in with the key."""
        return this_pc(peer_ip, headers) or (self.key is not None and self.signed_in(headers))

    def may_act(self, peer_ip: str, headers: dict) -> bool:
        """A request that runs the race: with a key, the X-Admin-Key header matching it or a
        browser signed in; without one, the relay's PC only."""
        if "x-admin-key" not in headers or not headers.get("content-type", "").startswith("application/json"):
            return False
        if self.key:
            return hmac.compare_digest(headers["x-admin-key"].encode(), self.key.encode()) or self.signed_in(headers)
        return this_pc(peer_ip, headers)

    def sign_in(self, peer_ip: str, form: bytes) -> tuple[str, str | None]:
        """A key typed in the sign-in page: ("ok", a new session's token), "wrong", "locked" (too
        many wrong ones from this address lately) or "off" (no key: the PC itself only)."""
        if not self.key:
            return "off", None
        now = self.clock()
        tries = [t for t in self.failures.get(peer_ip, []) if now - t < LOCKOUT_SECONDS]
        self.failures[peer_ip] = tries
        if len(tries) >= MAX_TRIES:
            return "locked", None
        typed = parse_qs(form.decode("utf-8", "replace")).get("key", [""])[0]
        if not hmac.compare_digest(typed.encode(), self.key.encode()):
            tries.append(now)
            return "wrong", None
        self.sessions = {t: u for t, u in self.sessions.items() if u > now}
        token = secrets.token_urlsafe(32)
        self.sessions[token] = now + SESSION_SECONDS
        return "ok", token

    @staticmethod
    def session_cookie(token: str) -> str:
        return f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}"


class Players:
    """The players signed in on their own page (/joueur): their game's room and name, once they
    gave the race's password as their games do (server.py checks it), for a session cookie. A
    player acts for themselves only (their wheel's duel)."""
    COOKIE = "pokerace_player"

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.sessions: dict[str, tuple[str, str, float]] = {}  # token -> (room, name, until)

    def sign_in(self, room: str, name: str) -> str:
        now = self.clock()
        self.sessions = {t: s for t, s in self.sessions.items() if s[2] > now}
        token = secrets.token_urlsafe(32)
        self.sessions[token] = (room, name, now + SESSION_SECONDS)
        return token

    def who(self, headers: dict) -> tuple[str, str] | None:
        """The signed-in player's (room, name), or None."""
        session = self.sessions.get(cookie(headers, self.COOKIE) or "")
        return session[:2] if session and session[2] > self.clock() else None

    def sign_out(self, headers: dict) -> None:
        self.sessions.pop(cookie(headers, self.COOKIE) or "", None)

    @classmethod
    def session_cookie(cls, token: str) -> str:
        return f"{cls.COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS if token else 0}"


_PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PokéRace · Organisation</title>
<style>
  :root {{ --bg: #f4f1ea; --card: #fff; --ink: #1d1d1f; --muted: #6b6b70; --line: #e2ddd2; --accent: #e8590c; --bad: #c92a2a; }}
  @media (prefers-color-scheme: dark) {{ :root {{ --bg: #16171a; --card: #202227; --ink: #ececf1; --muted: #9a9aa3; --line: #33353c; }} }}
  body {{ margin: 0; padding: 48px 16px; background: var(--bg); color: var(--ink); font: 15px/1.45 system-ui, sans-serif; }}
  main {{ max-width: 420px; margin: 0 auto; background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 20px; }}
  h1 {{ font-size: 20px; margin: 0 0 8px; }} p {{ color: var(--muted); margin: 0 0 14px; }} .bad {{ color: var(--bad); }}
  input, button {{ font: inherit; color: inherit; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); padding: 8px 10px; }}
  input {{ width: 100%; box-sizing: border-box; margin-bottom: 10px; }}
  button {{ background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; cursor: pointer; }}
  input:focus-visible, button:focus-visible {{ outline: 2px solid #1971c2; outline-offset: 2px; }}
  code {{ font-size: 13px; }}
</style></head>
<body><main><h1>PokéRace · Organisation</h1>{content}</main></body></html>"""


def sign_in_page(error: str = "") -> bytes:
    """The page that asks for the organiser key (`error`: why the last one was refused)."""
    content = ('<p>Page réservée à l’organisateur. Tape la clé d’organisation du serveur.</p>'
               + (f'<p class="bad" role="alert">{html.escape(error)}</p>' if error else "")
               + '<form method="post" action="/admin/login"><label for="key">Clé d’organisation</label>'
               '<input id="key" name="key" type="password" autocomplete="current-password" required autofocus>'
               '<button type="submit">Entrer</button></form>')
    return _PAGE.format(content=content).encode()


def closed_page() -> bytes:
    """The organiser's page asked for from elsewhere, when the relay has no key."""
    content = ('<p>Page réservée à l’organisateur.</p><p>Sur le PC du serveur, ouvre '
               '<code>http://localhost:8080/admin</code>. Pour la piloter d’un autre appareil, '
               'l’organisateur lance le serveur avec une clé (<code>POKERACE_ADMIN_KEY</code>).</p>')
    return _PAGE.format(content=content).encode()
