"""The Pal Pad filled by the race (Black 2, White 2: frontend/mp_palpad.h), so that duellists find each
other in the Wi-Fi Club without typing friend codes.

- Each game says its Wi-Fi profile once it has one (after its first Wi-Fi connection), and again on
  each connection: {"t": "wifi", "pid": its GameSpy profile id, "gc": its game code}, both from its
  DWCUserData.
- The relay makes its friend code (friend_key) and sends every game of the room the others' codes
  (Hub._pal_pads): {"t": "palpad", "friends": "NAME:KEY|NAME:KEY"}.
- Each game writes the ones it lacks in its Pal Pad, as the Pal Pad writes a code typed in there.
  The friendship is confirmed the first time both games are online together: at the duel, the
  relay takes both to the Club (frontend/mp_give.h).
"""
from __future__ import annotations

import hashlib
import struct

NAME_CHARS = 7  # a Pal Pad name's letters (the game's trainer names have as many)


def friend_key(pid: int, gamecode: int) -> int:
    """DWC_CreateFriendKey: the profile id, and above it the first byte of the MD5 of the profile id
    and the game code (both little-endian), halved. Checked against a Pal Pad of the 21 November
    race: profile 0x23FDB8F3 typed in as friend key 0x1B23FDB8F3."""
    return (hashlib.md5(struct.pack("<II", pid, gamecode)).digest()[0] >> 1) << 32 | pid


def friend_code(key: int) -> str:
    """A friend key as the games show it: 12 digits in threes of four."""
    digits = "%012d" % key
    return "-".join(digits[i:i + 4] for i in range(0, 12, 4))


def check_wifi(msg: dict) -> tuple[int, int] | None:
    """A game's Wi-Fi profile ("wifi"): its profile id (a GameSpy profile, positive) and game code;
    None if the message is not one."""
    pid, gc = msg.get("pid"), msg.get("gc")
    if type(pid) is not int or type(gc) is not int or not 0 < pid < 1 << 31 or not 0 <= gc < 1 << 32:
        return None
    return pid, gc


def listing(friends: list[tuple[str, int]], text) -> str:
    """The others' codes for a game: "NAME:KEY" between | signs, the names in the games' letters
    (`text`: server.overlay_text) and short enough for the Pal Pad."""
    clean = lambda name: "".join(c for c in text(name) if c not in ":|")[:NAME_CHARS]
    return "|".join("%s:%d" % (clean(name), key) for name, key in friends)
