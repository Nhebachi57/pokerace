"""PokeRace: the TM machine, a wheel bonus kept in the inventory (stolen like the others: a duel's
prize). Used from the player page, it gives the TM of the player's choice among their game's, in
their Bag (25 November 2026). Never an HM: the games' HMs are left out of the list they send.

Each randomized ROM has its own TMs: a game reads them from its code and sends them once a
connection ({"t": "tms", "moves": [TM01's move, ..., TM95's]}, frontend/mp_game.h, ReadTmMoves,
which skips the HMs): 95 in Gen 5 (its 6 HMs between TM92 and TM93), 92 in Platinum, HeartGold
and SoulSilver (26 November 2026). The page lists them by power, with their French
names (web/moves_fr.json: [name, power, type, category] by move number, Black 2 / White 2's
values, from PokéAPI's data).
"""
from __future__ import annotations

import json
from pathlib import Path

COUNT = 95       # TM01 to TM95 (Gen 5), no HM
COUNTS = (92, COUNT)  # a game's TMs: Gen 4's, Gen 5's
MAX_MOVE = 559   # the last move of Gen 5
MOVES_FILE = Path(__file__).with_name("web") / "moves_fr.json"
MOVES = json.loads(MOVES_FILE.read_text(encoding="utf-8"))


class BadTms(ValueError):
    pass


def check(msg: dict) -> list:
    """A game's TMs ({"t": "tms", "moves": [...]}): 92 or 95 move numbers."""
    moves = msg.get("moves")
    if not isinstance(moves, list) or len(moves) not in COUNTS or \
            not all(isinstance(m, int) and not isinstance(m, bool) and 1 <= m <= MAX_MOVE for m in moves):
        raise BadTms("bad tms")
    return moves


def item(tm: int) -> int:
    """The Bag item of TM number `tm` (1 to 95): TM01-92 are items 328-419, TM93-95 618-620 (the HMs,
    420-425, are never given)."""
    if not 1 <= tm <= COUNT:
        raise ValueError("no such TM")
    return 327 + tm if tm <= 92 else 525 + tm


def name(move: int) -> str:
    return MOVES[move][0]


def label(tm: int, move: int) -> str:
    return "CT%02d %s" % (tm, name(move))


def options(moves: list) -> list:
    """A game's TMs for its player's page, the strongest first (then by number)."""
    out = [{"tm": i + 1, "move": m, "name": name(m), "power": MOVES[m][1], "type": MOVES[m][2], "cat": MOVES[m][3]}
           for i, m in enumerate(moves)]
    return sorted(out, key=lambda o: (-o["power"], o["tm"]))
