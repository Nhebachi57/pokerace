"""The secret missions' bingo (strategy.py): at each episode's start, a 4x4 grid of objectives for
each player, the same for a 2v2 team; a line of four done (by each teammate, any line, in their
own game) is the episode's mission done.

Every objective can be done: it rests only on what the relay has seen the player do (a wild battle
in a zone, a bike ridden, a town been to), on their own Pokemon, steps, money and story, and on
SAFE's zones: places on the story's path with wild Pokemon on foot that no field move (Cut, Surf,
Strength...) keeps shut and the story never closes. Nothing rests on a species: the paired games'
duos play the two versions of a pair, randomised (their wild Pokemon and gifts differ). The
objectives come in themes (THEMES), a grid holding at most CAPS of each while others can fill it.
Some need what only a recent game tells (games.BINGO: its battles won, the items and Balls used, the
Pokedex, a rod): offered only when every player's game says it does.
"""

from __future__ import annotations

import math

SIZE = 4
CELLS = SIZE * SIZE
# The lines: the rows, the columns, the two diagonals (cells' indices, row by row).
LINES = tuple(tuple(r * SIZE + c for c in range(SIZE)) for r in range(SIZE)) + \
    tuple(tuple(r * SIZE + c for r in range(SIZE)) for c in range(SIZE)) + \
    (tuple(i * (SIZE + 1) for i in range(SIZE)), tuple((i + 1) * (SIZE - 1) for i in range(SIZE)))
MIN_THEMES = 6  # (fewer themes of objective than this that can be done: no grid yet)
CAP = 2         # one theme's cells in a grid, at most, while the other themes can fill it (asked by the player)
CAPS = {"wild": 3}

# Each kind's theme (CAP).
THEMES = {"wild": "wild", "zones": "wild", "weak": "wild", "strong": "wild", "box": "wild", "home": "wild", "place": "wild",
          "status": "wild", "fish": "wild",
          "walk": "steps", "bike": "steps", "surf": "steps",
          "levels": "training", "weaklv": "training",
          "spend": "money", "earn": "money",
          "rooms": "explore", "centers": "explore", "town": "explore",
          "trade": "mate", "meet": "mate", "near": "mate",
          "six": "team", "noko": "nerve",
          "story": "story", "badge": "story", "badgeclean": "story", "badgesmall": "story",
          "trainers": "fights", "trainerclean": "fights", "traineritem": "fights", "wildclean": "fights",
          "balls": "bag", "nopotion": "bag", "dex": "dex"}

# Each kind's counts for an episode of race.DEFAULT_MINUTES (strategy.py makes them to the room's
# episodes; PACED ones from the player's own pace once it is known).
WILD = (4, 6, 8, 10)      # wild battles
ZONES = (2, 3, 4)         # zones with a wild battle each (not scaled)
WEAK = (2, 4)             # wild battles with the weakest of the party first
STRONG = (2, 4)           # with the strongest first
BOX = (2, 3)              # with one from the PC first
HOME = (2, 3)             # in the zone where the first of the party was caught
PLACE = (2, 4)            # in one of SAFE's zones
STATUS = (1, 2)           # with a poisoned or paralysed one first
WALK = (1000, 2000)       # steps, any way
BIKE = (800, 1500)        # steps by bike
SURF = (150, 300)         # steps surfing
LEVELS = (4, 8)           # levels gained by the party
WEAKLV = (2, 4)           # by the weakest
SPEND = (1000, 3000)      # money spent (half the poorer one's at most)
EARN = (1500, 4000)       # money won (trainers, sales; not the relay's)
ROOMS = (4, 8)            # buildings (and caves) entered, each once
CENTERS = (2, 3)          # towns whose Pokemon Center was entered (not scaled)
TRAINERS = (2, 4)         # trainers beaten
WILDCLEAN = (1, 2)        # wild Pokemon beaten, the first of the party losing no HP
BALLS = (2, 4)            # Balls thrown
DEX = (2, 4)              # species seen for the first time (the Pokedex's)
FISH = (2, 3)             # wild Pokemon a rod brought
DEFAULTS = {"wild": WILD, "weak": WEAK, "strong": STRONG, "box": BOX, "home": HOME, "place": PLACE, "status": STATUS,
            "walk": WALK, "bike": BIKE, "surf": SURF, "levels": LEVELS, "weaklv": WEAKLV, "spend": SPEND, "earn": EARN,
            "rooms": ROOMS, "trainers": TRAINERS, "wildclean": WILDCLEAN, "balls": BALLS, "dex": DEX, "fish": FISH}
# Kinds whose counts follow the player's pace (strategy.Strategy._counts): their average for an
# episode, measured on the episodes before, times PACE ("story": its own, STORY_PACE).
PACED = ("wild", "walk", "bike", "surf", "levels", "spend", "earn", "rooms", "story", "trainers", "dex")
PACE = (1.0, 1.5)
STORY_PACE = 1.2
ROUND = {"walk": 50, "bike": 50, "surf": 10, "spend": 100, "earn": 100}  # (counts rounded to these)
MAX_PLACES = 3            # (SAFE's zones in one grid, at most)
STATUSES = 0x08 | 0x40 | 0x80  # a party entry's status byte: poison, paralysis, toxic
NEAR = 20                 # tiles between teammates for "near", for NEAR_SECONDS
NEAR_SECONDS = 60
SMALL_TEAM = 3            # "badgesmall": Pokemon in the party at most
BALL_PRICE = 200          # (a Poke Ball's: "balls" no more than the money buys)

# The zones on the story's path that a player who has been there can always come back to and meet
# wild Pokemon in, on foot: no field move needed on the way from the path, never closed by the story
# (by their maps' tables, rules.zone_name). Left out: those behind Cut, Rock Smash, Strength, Rock
# Climb or Surf (Ilex Forest, Mt Coronet, the Ice Path), a slope only a bike climbs (Route 206, 207),
# one-way ledges (Route 45, 46), the seasons' (Route 7, 8 in Unova).
SAFE = {
    "platinum_maps.json": {"Route 201", "Route 202", "Route 203", "Route 204", "Route 205", "Oreburgh Gate", "Mine de Charbourg",
                           "Forêt Vestigion", "Route 209", "Route 210", "Route 212", "Route 213", "Route 214", "Route 215",
                           "Route 216", "Route 217"},
    "hgss_maps.json": {"Route 29", "Route 30", "Route 31", "Route 32", "Caves Jumelles", "Route 33", "Route 34", "Route 35",
                       "Parc Naturel", "Tour Chétiflor", "Route 37", "Route 38", "Route 39", "Route 43",
                       "Route 1", "Route 22", "Route 3", "Route 24", "Route 25", "Route 5", "Route 6", "Route 11"},
    "bw1_maps.json": {"Route 1", "Route 2", "Route 3", "Vestiges du Rêve", "Grotte Parsemille", "Forêt d'Empoigne", "Route 4",
                      "Désert Délassant", "Route 5", "Route 16", "Route 6", "Route 9", "Route 10"},
    "bw2_maps.json": {"Route 19", "Route 20", "Ranch d'Amaillide", "Route 4", "Désert Délassant", "Route 5", "Route 16", "Route 6",
                      "Route 2", "Route 3", "Route 9", "Forêt d'Empoigne", "Grotte Parsemille"},
}


def counts(kind: str, rate: float, minutes: float, scale) -> tuple:
    """A kind's counts for a player: from their pace (`rate`, a minute's average; 0: not known) over
    an episode of `minutes`, else its DEFAULTS made to the episode (`scale`)."""
    if kind == "story":
        return (max(1, math.ceil(rate * minutes * STORY_PACE)),) if rate > 0 else ()
    if rate <= 0:
        return tuple(scale(n) for n in DEFAULTS[kind])
    step = ROUND.get(kind, 1)
    return tuple(max(step, int(rate * minutes * f / step + 0.5) * step) for f in PACE)


def options(facts: list) -> list:
    """The objectives every one of these players (one, or a 2v2 team's two) can do in the episode, as
    cells: {"kind", "n"(, "zone")}. `facts`, each player's (strategy.Strategy._bingo_facts): "zones",
    the zones where they may fight wild Pokemon (here, and SAFE's been to within reach); "places",
    those of SAFE's alone, not here; "mons", the party's Pokemon able to fight; "box", their own
    Pokemon out of the party; "home", the party's Pokemon caught in a zone of SAFE's within reach,
    not here; "status", one of them poisoned or paralysed; "money"; "bike", "surf", ridden or surfed
    before; "towns", the towns with a Pokemon Center within reach; "far", towns been to, far but within reach, before Fly;
    "trade", "meet", what a 2v2 team may do together; "six", six Pokemon of theirs alive, fewer in
    the party; "badge", their next badge due in about an episode; "story_left", the story's
    progress still to make (in %); "has", what their game tells (games.FEATURES); "catch", the
    Balls they may throw at most (none before their first or while an event refuses them; in a
    Nuzlocke, a Ball for each zone within reach whose first catch is still to make); "fished", a
    rod used of late; "n", each kind's counts (counts)."""
    if not facts:
        return []
    every = lambda key: all(f[key] for f in facts)
    has = lambda *what: all(set(what) <= f["has"] for f in facts)
    each = lambda key: min(f[key] for f in facts)
    n = lambda kind: tuple(min(ns) for ns in zip(*(f["n"][kind] for f in facts)))
    cells = lambda kind, ns: [{"kind": kind, "n": k} for k in ns]
    out = []
    if every("zones"):
        out += cells("wild", n("wild"))
        out += cells("zones", [k for k in ZONES if k <= min(len(f["zones"]) for f in facts)])
        if each("mons") >= 2:
            out += cells("weak", n("weak")) + cells("strong", n("strong"))
        if every("box"):
            out += cells("box", n("box"))
        if every("home"):
            out += cells("home", n("home"))
        if every("status"):
            out += cells("status", n("status"))
        places = sorted(set.intersection(*(set(f["places"]) for f in facts)))[:MAX_PLACES]
        out += [{"kind": "place", "zone": z, "n": k} for z in places for k in n("place")]
        if has("beaten") and each("mons") >= 1:
            out += cells("wildclean", n("wildclean"))
        if has("balls"):
            out += cells("balls", [k for k in n("balls") if k <= each("catch") and k * BALL_PRICE <= each("money")])
    if has("fishing") and every("fished"):
        out += cells("fish", n("fish"))
    if has("items"):
        out += cells("nopotion", (1,))
    if has("trainers"):
        out += cells("trainers", n("trainers"))
        if each("mons") >= 1:
            out += cells("trainerclean", (1,))
        if has("items"):
            out += cells("traineritem", (1,))
    if has("dex"):
        out += cells("dex", n("dex"))
    out += cells("walk", n("walk"))
    if every("bike"):
        out += cells("bike", n("bike"))
    if every("surf"):
        out += cells("surf", n("surf"))
    if each("mons") >= 1:
        out += cells("levels", n("levels"))
    if each("mons") >= 2:
        out += cells("weaklv", n("weaklv"))
    half = each("money") // 2 // 100 * 100
    out += cells("spend", sorted({min(k, half) for k in n("spend")} - {0}))
    out += cells("earn", n("earn"))
    out += cells("rooms", n("rooms"))
    out += cells("centers", [k for k in CENTERS if k <= each("towns")])
    out += [{"kind": "town", "zone": z, "n": 1} for z in sorted(set.intersection(*(set(f["far"]) for f in facts)))[:1]]
    if len(facts) == 2:
        out += cells("trade", (1,) if every("trade") else ())
        out += cells("meet", (1,) if every("meet") else ()) + cells("near", (1,) if every("meet") else ())
    if every("six"):
        out += cells("six", (1,))
    out += cells("noko", (1,))
    if all(f["n"]["story"] for f in facts):
        out += cells("story", [k for k in n("story") if k <= each("story_left")])
    if every("badge"):
        out += cells("badge", (1,)) + cells("badgeclean", (1,)) + cells("badgesmall", (1,))
    unique = []
    for cell in out:  # (a short episode's counts may meet: each objective once)
        if cell not in unique:
            unique.append(cell)
    return unique


def grid(rng, cells: list) -> list | None:
    """A grid of these objectives (options): every theme in it at least once, at most CAPS of each
    while the others can fill it, and within a theme its kinds before the same kind twice; None when
    too few can be done (MIN_THEMES, CELLS)."""
    pool = {}
    for cell in cells:
        pool.setdefault(THEMES[cell["kind"]], {}).setdefault(cell["kind"], []).append(dict(cell))
    if len(pool) < MIN_THEMES or len(cells) < CELLS:
        return None
    out, used = [], {}

    def take(theme):
        kinds = sorted(k for k, v in pool[theme].items() if v)
        new = [k for k in kinds if all(c["kind"] != k for c in out)]
        mine = pool[theme][rng.choice(new or kinds)]
        out.append(mine.pop(rng.randrange(len(mine))))
        used[theme] = used.get(theme, 0) + 1

    for theme in sorted(pool):
        take(theme)
    more = 0
    while len(out) < CELLS:
        open_ = [t for t in sorted(pool) if any(pool[t].values()) and used[t] < CAPS.get(t, CAP) + more]
        if open_:
            take(rng.choice(open_))
        else:
            more += 1  # (too few themes for their caps: one more cell each)
    rng.shuffle(out)
    return out


def fresh() -> dict:
    """A player's counts, at their grid's start."""
    return {"wild": 0, "zones": [], "weak": 0, "strong": 0, "box": 0, "home": 0, "places": {}, "status": 0, "walk": 0, "bike": 0,
            "surf": 0, "levels": 0, "weaklv": 0, "lv": {}, "spend": 0, "earn": 0, "rooms": [], "centers": [], "towns": [],
            "trade": 0, "meet": 0, "near": 0, "near_s": 0, "six": 0, "ko": 0, "end": False, "story": 0, "badge": 0,
            "badgeclean": 0, "badgesmall": 0, "trainers": 0, "trainerclean": 0, "traineritem": 0, "wildclean": 0,
            "balls": 0, "potion": 0, "dex": 0, "fish": 0}


def wild(got: dict, start: dict, zone: str, lead: list | None, fish: bool = False) -> None:
    """A wild battle in `zone`, `lead` (a party entry) first in the party, a rod's (`fish`) or not,
    into a player's counts."""
    pid = lead[6] if lead else None
    got["wild"] += 1
    got["fish"] = got.get("fish", 0) + fish  # (a grid of before has none)
    if zone not in got["zones"]:
        got["zones"].append(zone)
    got["places"][zone] = got["places"].get(zone, 0) + 1
    got["weak"] += pid in start["weak"]
    got["strong"] = got.get("strong", 0) + (pid in start.get("strong", ()))  # (a grid of before has none)
    got["box"] += pid in start["box"]
    got["home"] += start["home"].get(pid) == zone
    got["status"] = got.get("status", 0) + bool(lead and lead[4] & STATUSES)


def progress(cell: dict, got: dict) -> int:
    """How much of a cell's count a player has."""
    kind = cell["kind"]
    if kind == "zones":
        return len(got["zones"])
    if kind == "place":
        return got["places"].get(cell["zone"], 0)
    if kind in ("rooms", "centers"):
        return len(got.get(kind, ()))
    if kind == "town":
        return int(cell["zone"] in got.get("towns", ()))
    if kind in ("noko", "nopotion"):  # (an episode with none: known only at its end)
        return int(bool(got.get("end")) and not got.get("ko" if kind == "noko" else "potion"))
    return got.get(kind, 0)


def ticked(cells: list, got: dict) -> list:
    """Which of a grid's cells a player has done."""
    return [progress(c, got) >= c["n"] for c in cells]


def line(*ticks: list) -> bool:
    """Whether every one of these players (their ticked) has a line done: any row, column or
    diagonal each, not the same for all (asked by the player)."""
    return all(any(all(t[i] for i in cells) for cells in LINES) for t in ticks)


def _num(n: int) -> str:
    return format(n, ",").replace(",", " ")  # (no break inside "1 500")


def text(cell: dict, place: str = "", mate: str = "", soullink: bool = False) -> str:
    """A cell's objective, in French and short (a phone's grid: player.html): `place`, its zone's
    name; `mate`, the teammate's."""
    n, kind = cell["n"], cell["kind"]
    plural = "s" if n > 1 else ""
    battles = "%d sauvage%s" % (n, plural)
    levels = "%d niveau%s" % (n, "x" if n > 1 else "")
    return {"wild": "Affronte " + battles,
            "zones": "Sauvages dans %d zones" % n,
            "weak": "%s, ton plus faible en tête" % battles,
            "strong": "%s, ton plus fort en tête" % battles,
            "box": "%s, un Pokémon sorti du PC en tête" % battles,
            "home": "%s là où ton Pokémon de tête a été capturé" % battles,
            "place": "%s : %s" % (battles, place),
            "status": "%s, un Pokémon empoisonné ou paralysé en tête" % battles,
            "walk": "Fais %s pas" % _num(n),
            "bike": "Fais %s pas à vélo" % _num(n),
            "surf": "Fais %s pas en surfant" % _num(n),
            "levels": "Gagne %s en tout" % levels,
            "weaklv": "Ton plus faible gagne %s" % levels,
            "spend": "Dépense %s P$" % _num(n),
            "earn": "Gagne %s P$ (dresseurs, ventes)" % _num(n),
            "rooms": "Entre dans %d bâtiments différents" % n,
            "centers": "Passe au Centre Pokémon de %d villes" % n,
            "town": "Retourne à %s" % place,
            "trade": ("Échange une paire liée avec %s (Club Wi-Fi)" if soullink else "Échange un Pokémon avec %s (Club Wi-Fi)") % mate,
            "meet": "Retrouve %s dans la même zone" % mate,
            "near": "Reste à moins de %d cases de %s pendant 1 min" % (NEAR, mate),
            "six": "Aie 6 Pokémon dans ton équipe",
            "noko": "Aucun K.O. de tout l'épisode",
            "story": "Avance l'histoire de %d %%" % n,
            "badge": "Gagne ton prochain badge",
            "badgeclean": "Gagne ton prochain badge sans aucun K.O.",
            "badgesmall": "Gagne ton prochain badge avec %d Pokémon au plus" % SMALL_TEAM,
            "trainers": "Bats %d dresseur%s" % (n, plural),
            "trainerclean": "Bats un dresseur sans perdre de PV",
            "traineritem": "Bats un dresseur sans utiliser d'objet",
            "wildclean": "Bats %s sans que ton Pokémon de tête perde de PV" % battles,
            "balls": "Lance %d Poké Ball%s" % (n, plural),
            "nopotion": "N'utilise aucune potion de tout l'épisode",
            "dex": "Vois %d espèce%s nouvelle%s" % (n, plural, plural),
            "fish": "Pêche %d Pokémon" % n,
            }[kind]
