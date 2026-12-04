"""The games a PokeRace is played on, and what differs between them.

The versions of a pair race together (HeartGold with SoulSilver, Black with White, Black 2 with
White 2): they share their maps, their saves and their Pokemon, so the relay keys grids, maps and
pages by the pair (its `Family`, named after its first version's three letters), never by a game's
own code. Platinum is a pair of one.

What a player's own build of the game can do (draw the others, read its party, apply an effect)
each game says as it joins (its "caps": server.check_caps), and the pages offer only what the room's
games can do. What this repository's build of each pair does is here too (Family.has, Family.kinds):
for a game that does not say, and for the pages' view of a game no one plays (server.Hub.preview).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import effects as fx
from episodes import MOD_KINDS

WEB = Path(__file__).resolve().parent / "web"  # (the maps' tables, Family.maps)
# What this repository's build of every pair announces (frontend/multiplayer.h, Capabilities): the
# wheel's slots, the random events' rules (frontend/mp_rules.h) and the streak's legend (mp_give.h).
KINDS = frozenset(fx.GAME_KINDS) | MOD_KINDS | {"givemon"}
# The rare Pokemon of the wheel's Rencontre rare and the Migration event, as each game has them
# (frontend/mp_game.h, MpGame::RareSpecies: Eevee, Riolu, Gible, Larvitar, Dratini, Bagon, Beldum,
# Munchlax, Togepi, Scyther, Lapras, Ralts); the organiser may give each pair its own (server.Hub.rares),
# MAX_RARES at most (as many as the games read). Until then, these and every generation's base
# starters that the pair's Pokedex has (default_rares: Kanto's to Unova's).
RARES = (133, 447, 443, 246, 147, 371, 374, 446, 175, 123, 131, 280)
STARTERS = (1, 4, 7, 152, 155, 158, 252, 255, 258, 387, 390, 393, 495, 498, 501,
            650, 653, 656, 722, 725, 728, 810, 813, 816, 906, 909, 912)
MAX_RARES = 64


def starter(species: int) -> bool:
    """Whether a species is a starter or one of its two evolutions (STARTERS' lines)."""
    # shortcut: a randomised ROM's starter is any species (rules.Tracker.update keeps a lone one too).
    return any(s <= species <= s + 2 for s in STARTERS)


def default_rares(key: str) -> list:
    """A pair's rare Pokemon until the organiser chooses its own (RARES, STARTERS)."""
    return [s for s in RARES + STARTERS if s <= FAMILIES[key].species]

# The legendaries and the mythicals (the Ultra Beasts and the Paradox Pokemon are not): the
# Nuzlocke's static clause lets them be caught wherever they are met (rules.Tracker.encounter), in
# any game. After the fifth generation, only a Black 2 hack's (its caps' "species").
LEGENDARIES = frozenset({144, 145, 146, 150, 151, 243, 244, 245, 249, 250, 251, 377, 378, 379, 380, 381, 382, 383,
                         384, 385, 386, 480, 481, 482, 483, 484, 485, 486, 487, 488, 489, 490, 491, 492, 493, 494,
                         638, 639, 640, 641, 642, 643, 644, 645, 646, 647, 648, 649,
                         716, 717, 718, 719, 720, 721,
                         772, 773, 785, 786, 787, 788, 789, 790, 791, 792, 800, 801, 802, 807, 808, 809,
                         888, 889, 890, 891, 892, 893, 894, 895, 896, 897, 898, 905,
                         1001, 1002, 1003, 1004, 1007, 1008, 1014, 1015, 1016, 1017, 1024, 1025})


# What a game can do beyond the wheel's effects (its caps' "has", frontend/multiplayer.h):
#  peers: draws the other players on its overworld; map: sends its outdoors' grid;
#  badges, money, playtime, league, progress: reads them in its save (the state's fields);
#  party: sends its party; encounters: sends its wild battles and keeps the Nuzlocke's "no catch";
#  wifi: its Wi-Fi Club's battles reach the other players (the duels);
#  BINGO, the bingo's objectives (strategy.py): trainers: says its trainer battles won ("battle"
#  lines); beaten: its wild Pokemon beaten; items: the items used in a battle and the healing ones
#  ("potion"); balls: the Balls thrown; dex: the Pokedex's species seen (the state's "dex");
#  fishing: a wild battle a rod brought (the encounter's "fish"). Only a build that says so has them.
BINGO = frozenset({"trainers", "beaten", "items", "balls", "dex", "fishing"})
FEATURES = frozenset({"peers", "map", "badges", "money", "playtime", "league", "progress", "party", "encounters", "wifi"}) | BINGO
# The pages' options, and what they need of every game in the room.
OPTIONS = {
    "modes": {"party", "encounters"},      # the Nuzlocke and the Soul-Link
    "map": {"map"},                        # the race pages' map
    "tiles": {"map"},                      # event and catch-up tiles, the map's calibration (and a maps' table)
    "lean": {"progress"},                  # the wheel's lean on the gaps in the story
    "visibility": {"peers"},               # who sees whom on their game
    "duels": {"wifi", "badges", "money"},  # the wheel's duels and the duel card
    "bets": {"money", "badges"},           # bets on the next badge and bounties (the player pages)
    "missions": {"party", "badges"},
    "revenge": {"badges"},                 # the least advanced (by the story, the badges) chooses
}
# The relay's own slots of the wheel that need something of the player's game (the others any game).
KIND_NEEDS = {"steal": {"money"}, "auction": {"money"}, "duel": OPTIONS["duels"], "scout": {"peers"}, "blind": {"peers"}}


@dataclass(frozen=True)
class Family:
    key: str          # the first version's code, its first three letters: CPU, IPK, IRB, IRE
    name: str         # in French, for the pages
    gen: int          # the engine: 4 (Platinum, HeartGold, SoulSilver) or 5 (Black, White and their sequels)
    species: int      # the highest species number of their Pokedex
    badges: int       # the badges on the way to the finish line
    finish: str       # what the winner did, in French ("X a battu Red en premier"): their game's "league" then
    regions: tuple    # the regions of their map, the first shown first
    maps: str | None  # their maps' table in web/ (names, towns and routes), None while there is none
    fixed: frozenset  # their fixed encounters, caught wherever they are met (with LEGENDARIES)
    has: frozenset = frozenset()  # what this build of their game does (FEATURES), for a game that does not say
    # The wheel's slots this build of their game does (frontend/multiplayer.h, Capabilities): for the
    # pages' view of their game with none launched. Empty: it does not join the race yet.
    kinds: frozenset = frozenset()


FAMILIES = {f.key: f for f in (
    # (Drifloon, Spiritomb and Rotom: Platinum has them only as fixed encounters.)
    Family("CPU", "Platine", 4, 493, 8, "est entré au Panthéon", ("Sinnoh",), "platinum_maps.json",
           frozenset({425, 442, 479}), FEATURES - BINGO, KINDS),
    # (The race goes on after the Johto League, through Kanto's badges, to Red on Mt. Silver's top.
    # Electrode, Lapras, Snorlax, Sudowoodo: fixed encounters; the Lake of Rage's red Gyarados is a
    # shiny, caught by the shiny clause.)
    Family("IPK", "Or HeartGold / Argent SoulSilver", 4, 493, 16, "a battu Red au sommet du Mont Argenté",
           ("Johto", "Kanto"), "hgss_maps.json", frozenset({101, 131, 143, 185}), FEATURES - BINGO, KINDS),
    # (Volcarona, in the Relic Castle. Their finish: their first game clear, Ghetsis beaten and the
    # credits, the Hall of Fame coming only after the League's second round. Their maps' table is
    # made from a ROM (tools/bw1/maps_table.py): none until it is. Their Wi-Fi Club's duels: a battle
    # played to the end on one PC through the test bridge, 6 November 2026 (docs/multiplayer.md).
    # Their shiny: the wild Pokemon's personality made shiny, frontend/mp_game.h EnteredGen5Setup.)
    Family("IRB", "Noir / Blanc", 5, 649, 8, "a terminé l'histoire", ("Unys",),
           "bw1_maps.json" if (WEB / "bw1_maps.json").is_file() else None, frozenset({637}),
           FEATURES - BINGO, KINDS),
    Family("IRE", "Noir 2 / Blanc 2", 5, 649, 8, "est entré au Panthéon", ("Unys",), "bw2_maps.json", frozenset({637}),
           FEATURES - BINGO, KINDS),
)}
# Each version (a code's first three letters, any language): its pair and its own name.
VERSIONS = {"CPU": ("CPU", "Platine"), "IPK": ("IPK", "Or HeartGold"), "IPG": ("IPK", "Argent SoulSilver"),
            "IRB": ("IRB", "Noir"), "IRA": ("IRB", "Blanc"), "IRE": ("IRE", "Noir 2"), "IRD": ("IRE", "Blanc 2")}
# What a game may send, whichever it is: up to Pecharunt, a Black 2 hack's later Pokemon by their
# national numbers (frontend/basegame.h; the families' own species stop at Genesect).
SPECIES = 1025
BADGES = max(f.badges for f in FAMILIES.values())
DEFAULT_BADGES = 8  # a game not listed here (it still races, with the emulator's effects)


def family_key(code: str) -> str:
    """A game code's pair (CPUE, CPUF: CPU; IPGE: IPK). A game not listed is a pair of its own."""
    return VERSIONS.get(code[:3], (code[:3],))[0]


def family(code: str | None) -> Family | None:
    return FAMILIES.get(family_key(code)) if code else None


def top_species(code: str | None, said: int | None = None) -> int:
    """The highest national number a player's game has: what it said (its caps' "species", a Black 2
    hack's later Pokemon), else its pair's Pokedex (Family.species)."""
    if said:
        return said
    f = family(code)
    return f.species if f else SPECIES


def badges(code: str | None) -> int:
    """The badges on the way to a game's finish line."""
    f = family(code)
    return f.badges if f else DEFAULT_BADGES


def same(a: str, b: str) -> bool:
    """Two games that race together (the same pair, in any language)."""
    return family_key(a) == family_key(b)


def fixed(code: str | None) -> frozenset:
    """The Pokemon a game's Nuzlocke lets catch wherever they are met: the legendaries and its fixed
    encounters."""
    f = family(code)
    return LEGENDARIES | f.fixed if f else LEGENDARIES


def has(code: str | None) -> frozenset:
    """What a game's pair's build does (Family.has), for a game that does not say."""
    f = family(code)
    return f.has if f else frozenset()


def can(has: set, code: str | None) -> dict:
    """The pages' options a room may offer (OPTIONS), what its games all do being `has`."""
    f = family(code)
    out = {option: needs <= has for option, needs in OPTIONS.items()}
    out["tiles"] = out["tiles"] and (code is None or bool(f and f.maps))  # (the towns and routes to put them in)
    return out


def version_name(code: str) -> str:
    return VERSIONS.get(code[:3], ("", code))[1]


def public() -> dict:
    """The pairs, for the pages: {key: {name, badges, finish, regions, maps}} and each version's."""
    return {"families": {k: {"name": f.name, "gen": f.gen, "species": f.species, "badges": f.badges, "finish": f.finish,
                             "regions": list(f.regions), "maps": f.maps} for k, f in FAMILIES.items()},
            "versions": {v: {"family": k, "name": n} for v, (k, n) in VERSIONS.items()}}
