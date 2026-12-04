"""The wheel's duel (effects.py's "duel" slot): the player who spun it picks a rival, and the
organiser says who won (server.py: Hub.duel_action).

- One an episode at most, rare on the wheel and the tiles (their weight 0.5): they broke the race's
  pace (21 November 2026).
- At the pause (battle mode, the mutator's duel_pause): a rival chosen while the episode runs is
  fought at its end, in the pause, the race never stopped for it; the others wait the duel out
  there, and the next episode starts once it is settled.
- The stake (STAKE), no money: the winner takes one of the loser's kept bonuses, at random, or with
  none kept chooses the loser's malus of three on their page (Strategy._duel_prize).
- The level: the Wi-Fi Club's own "Level 50" rule, which puts every Pokemon of both players at
  level 50 for the battle (the game's text: "the levels of all participating Pokemon will be
  temporarily changed to the set level"). Nothing to leave at the PC, and a team caught late is
  not crushed by one levelled up.
- From the first badge (FIRST_BADGES): before it a player has not reached a Pokémon Center's
  Wi-Fi Club, nor much of a team to bring. The wheel gives a duel to such players only, and only
  when a rival is one too (server.py: Hub._useless).
"""
from __future__ import annotations

from dataclasses import dataclass

FIRST_BADGES = 1
LEVEL = 50  # the Wi-Fi Club's level rule the duellists choose ("Level 50")
STAKE = "le gagnant prend un bonus gardé du perdant, ou choisit son malus s'il n'en a pas"


def ready(badges) -> bool:
    """Whether a player with this many badges (None: not known yet) can duel."""
    return (badges or 0) >= FIRST_BADGES


@dataclass
class Duel:
    id: int
    by: str                      # who spun the wheel, and chooses whom to duel
    against: str | None = None   # on: the duel is fought
    rival: str | None = None     # chosen, not fought yet: imposed by the race (the Brothers' duel event), or waiting for the pause
    why: str = ""                # what imposed it, for the pages
    later: bool = False          # chosen while the episode ran: fought at its end (Hub._duel_at_pause)

    @property
    def fighting(self) -> bool:
        return self.against is not None

    def public(self) -> dict:
        return {"id": self.id, "by": self.by, "against": self.against, "level": LEVEL, "rival": self.rival, "why": self.why,
                "later": self.later, "stake": STAKE}
