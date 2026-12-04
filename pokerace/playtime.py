"""PokeRace: each game's play time against the time the race let its player play.

A game sends its save's play time (seconds, the game's own counter: it runs only while the game
does). The relay adds up the time its player was free to play: an episode running, their duel in
the duels' battle mode, and a Turbo bonus's extra game time. Play time beyond that is play
outside the race (the game run without the relay, an offline save...); play time that goes back
is an older save loaded. Both are for the organiser's page only (server.py strips them).

Time the race gave and the game did not use (the pause menu, a freeze, a slow computer) is not
kept for later: it would let a player play that much outside the race unseen.
"""
from __future__ import annotations

from dataclasses import dataclass

GRACE = 120  # seconds of play over the race's before a player is shown (a slow link, a late pause)
BACK = 30    # seconds back before a save loaded again is shown (a second or two is the timing)


@dataclass
class Played:
    last: int | None = None  # the play time the game last sent
    free: float = 0.0        # seconds the race gave since then
    turbo: float = 0.0       # game seconds that speed bonuses gave on top, not used yet
    extra: float = 0.0       # seconds played outside the race so far
    back: int = 0            # how far the last save loaded again went back, in seconds


class Watch:
    """The play times of a room's players (by name)."""

    def __init__(self):
        self.players: dict[str, Played] = {}

    def give(self, name: str, seconds: float) -> None:
        """`seconds` the race let a player play (Hub.tick, while it does)."""
        self.players.setdefault(name, Played()).free += seconds

    def speed(self, name: str, factor: int, secs: float) -> None:
        """A Turbo bonus sent: `factor` times the game time for `secs` of play, that is so many
        game seconds more, used when the game shows them (its timer stops in the pause menu)."""
        self.players.setdefault(name, Played()).turbo += (max(1, int(factor)) - 1) * float(secs)

    def seen(self, name: str, playtime: int, tracking: bool) -> None:
        """A play time from a player's game; `tracking`: the race is on (before it, and with the
        mutator's locks off, it only becomes where counting starts)."""
        p = self.players.setdefault(name, Played())
        if p.last is not None and tracking:
            gone = playtime - p.last
            if gone < 0:
                if -gone >= BACK:
                    p.back = -gone
            else:
                fast = min(max(0.0, gone - p.free), p.turbo)
                p.turbo -= fast
                p.extra = max(0.0, p.extra + gone - p.free - fast)
        p.last, p.free = playtime, 0.0

    def report(self, name: str) -> dict:
        """What the organiser is shown about a player: seconds outside the race, a save loaded again."""
        p = self.players.get(name)
        if p is None:
            return {}
        return {**({"offrace": int(p.extra)} if p.extra >= GRACE else {}), **({"back": p.back} if p.back else {})}
