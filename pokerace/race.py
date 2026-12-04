"""A PokeRace's episodes: one timer per room, started, paused and reset by the organiser.

    idle --start--> running --pause--> paused --start--> running --(time up)--> over
    over --start--> running (the next episode)          any --reset--> idle (episode 0)
    any --set--> paused (running stays running) at the organiser's episode and time left

The games are held (frozen) while a race is paused or over (multiplayer.h), so an episode is
the same length of play for everyone. A "bug pause" is a pause that holds no game: the clock
stops but everyone plays on (to add each other as friends, say) until a plain pause or start.
"""
from __future__ import annotations

import time
from typing import Callable

IDLE, RUNNING, PAUSED, OVER = "idle", "running", "paused", "over"
DEFAULT_MINUTES = 20
MIN_MINUTES, MAX_MINUTES = 1, 180
MAX_EPISODE = 999


class RaceError(Exception):
    """An action the race cannot take now (the organiser is told why)."""


class Race:
    def __init__(self, minutes: float = DEFAULT_MINUTES, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.duration = 0.0
        self.set_minutes(minutes)
        self.state = IDLE
        self.episode = 0
        self.played = 0.0            # seconds of this episode played before `since`
        self.since: float | None = None  # when it last started running
        self.bug = False             # paused with the games left free

    def left(self) -> float:
        played = self.played + (self.clock() - self.since if self.state == RUNNING and self.since is not None else 0)
        return max(0.0, self.duration - played)

    def elapsed(self) -> float:
        """The race's played time so far, its earlier episodes counted whole: an episode's worth
        from the end of one episode is all of the next (an effect "for an episode")."""
        return 0.0 if self.episode < 1 else (self.episode - 1) * self.duration + self.duration - self.left()

    def start(self) -> None:
        """The next episode (from idle or over), or the paused one again."""
        if self.state == RUNNING:
            raise RaceError("the episode is already running")
        if self.state in (IDLE, OVER):
            self.episode += 1
            self.played = 0.0
        self.state = RUNNING
        self.since = self.clock()
        self.bug = False

    def pause(self) -> None:
        if self.state == PAUSED and self.bug:   # the games held again
            self.bug = False
            return
        if self.state != RUNNING:
            raise RaceError("the episode is not running")
        self.played += self.clock() - self.since
        self.since = None
        self.state = PAUSED

    def bug_pause(self) -> None:
        """The clock stopped with every game left running (nothing reset)."""
        if self.state == RUNNING:
            self.pause()
        elif self.state != PAUSED:
            raise RaceError("the episode is not under way")
        self.bug = True

    def reset(self) -> None:
        self.state, self.episode, self.played, self.since, self.bug = IDLE, 0, 0.0, None, False

    def set_position(self, episode, left) -> None:
        """The race put where the organiser says: episode `episode` with `left` seconds of it to
        play (after the relay was restarted, say). A running episode runs on from there; any other
        waits paused (over, with no time left) for the organiser to start it."""
        if isinstance(episode, bool) or not isinstance(episode, int) or not 1 <= episode <= MAX_EPISODE:
            raise RaceError("episodes go from 1 to %d" % MAX_EPISODE)
        if isinstance(left, bool) or not isinstance(left, (int, float)) or not 0 <= left <= self.duration:
            raise RaceError("the time left goes from 0 to an episode's length (%d min)" % (self.duration // 60))
        self.episode = episode
        self.played = self.duration - float(left)
        if self.state == RUNNING:
            self.since = self.clock()
        else:
            self.since = None
            self.state = PAUSED if left > 0 else OVER
            self.bug = self.bug and left > 0

    def set_minutes(self, minutes) -> None:
        # (A running episode keeps what it has played: only its end moves.)
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not MIN_MINUTES <= minutes <= MAX_MINUTES:
            raise RaceError("an episode lasts %d to %d minutes" % (MIN_MINUTES, MAX_MINUTES))
        self.duration = float(minutes) * 60

    def tick(self) -> bool:
        """True when the running episode has just run out (it is then over)."""
        if self.state == RUNNING and self.left() <= 0:
            self.played, self.since, self.state = self.duration, None, OVER
            return True
        return False

    @property
    def holding(self) -> bool:
        return self.state in (PAUSED, OVER) and not self.bug

    def snapshot(self) -> dict:
        return {"state": self.state, "ep": self.episode, "left": int(self.left() * 1000), "total": int(self.duration * 1000),
                **({"bug": True} if self.bug else {})}

    def message(self) -> dict:
        return {"t": "race", **self.snapshot()}
