"""Where the players can walk, so that event tiles land where they can get to before the episode ends.

The game's own map data, read from the organiser's ROM (the relay's --roms; nothing of it is kept or
sent anywhere): the outdoors' grid of maps (matrix 0 of the map matrices' archive) and each map's 32
by 32 terrain attributes (the land data's archive). A tile can be walked on when its collision bit is
clear and its behaviour is not water. The formats are those of pokeplatinum's
docs/maps/file_format_specifications.md (Pokemon Platinum, in any language) and pokeheartgold's
(HeartGold and SoulSilver: a sound block before the attributes, and more kinds of water): FORMATS.
Black 2 and White 2 keep theirs otherwise (pokebw2's tools/data/map_matrix_data.py and
map_terrain_data.py, src/ov036/map_attr.c): _gen5. Their terrain does not join all that their players
walk between (the stairs from Route 19 down to Aspertia City are walls in it), so with it the walks
still go by whole maps, but the tiles only on its walkable ground (Terrain.walks).

What that data does not know: what the story or the field moves keep shut (trees to Cut, rocks,
people in the way). A tile can still be behind one of those; the short walks keep them few.
"""
from __future__ import annotations

import struct
from collections import deque
from pathlib import Path

import games

TILES = 32                 # a map's width and height in tiles
EMPTY = 0xFFFF             # a cell of the matrix with no land
COLLISION = 0x8000         # TERRAIN_ATTRIBUTES_COLLISION_MASK
BEHAVIOUR = 0xFF
# The water no one walks on: the behaviours src/map_tile_behavior.c flags surfable, less the
# bridges over water (walked on).
WATER = frozenset({0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x19, 0x22, 0x2A, 0x50, 0x51, 0x52, 0x53})
ATTRIBUTES_OFFSET, ATTRIBUTES_SIZE = 0x10, 0x800
SOUND_BLOCK = 0x1234       # HeartGold, SoulSilver: the land data's sound block, before the attributes
# Each pair's map files (games.py's keys): the archives of the map matrices and of the land data,
# whether a sound block (u16 SOUND_BLOCK, u16 its length, the length in bytes) comes before the
# attributes, and the behaviours that are water (pokeheartgold's src/metatile_behavior.c adds three).
FORMATS = {
    "CPU": {"matrix": "fielddata/mapmatrix/map_matrix.narc", "land": "fielddata/land_data/land_data.narc",
            "sound": False, "water": WATER},
    "IPK": {"matrix": "a/0/4/1", "land": "a/0/6/5", "sound": True, "water": WATER | {0x73, 0x78, 0x7C}},
    "IRE": {"matrix": "a/0/0/9", "land": "a/0/0/8", "gen": 5},
    # (Black and White: the same archives and matrices, aletheia's src/game/ov010/map_matrix.c.)
    "IRB": {"matrix": "a/0/0/9", "land": "a/0/0/8", "gen": 5},
}
GAMES = tuple(FORMATS)
# A ROM hack's own maps, for the game its players' games say they are (games.py knows the hack by its
# own code: its icons are its own): Pokemon Boundless Black 2's, Black 2's (it plays as Black 2).
HACKS = {"IMW": "IRE"}


def base_key(code: str) -> str:
    """The pair whose maps a ROM's are (games.family_key, a hack's its game's)."""
    key = games.family_key(code)
    return HACKS.get(key, key)
# Black 2 and White 2. A matrix: u16 whether it gives each cell's zone, u16 0, u16 width, u16 height,
# each cell's map (u32, NO_MAP for none), then each cell's zone (u32). A map's file starts with its kind
# (its layers of terrain: "GC" has a second, a bridge's over the ground, "NG" none) and from byte 8 the
# offsets of its layers and of their end. A layer: u16 width, u16 height, then 8 bytes a tile, the last
# four its type: its class in the low half (NO_CLASS: none) and its flags in the high one, less the top bit.
NO_MAP = 0xFFFFFFFF
LAYERS = {b"WB": 1, b"GC": 2, b"NG": 0}
NO_CLASS = (0xFF, 0xFFFF)
BLOCKED = 0x1 | 0x2        # TILE_FLAG_COLLISION, TILE_FLAG_WATER (pokebw2's include/field/field_map.h)
SPECK = 32                 # fewer tiles than this, walled in: no tile there (a ledge's top, a gap in a fence)
NEAREST_STEPS = 8          # no tile this close to a player: it would go off as soon as it is placed


class RomError(Exception):
    """A ROM that is not what it should be (the relay goes on without its terrain)."""


def _read(f, offset: int, size: int) -> bytes:
    f.seek(offset)
    data = f.read(size)
    if len(data) != size:
        raise RomError("the ROM is cut short")
    return data


def rom_files(f) -> dict[str, tuple[int, int]]:
    """The ROM's files by path, each with where it starts and ends in the ROM."""
    fnt_off, fnt_size, fat_off, fat_size = struct.unpack("<IIII", _read(f, 0x40, 16))
    fnt, fat = _read(f, fnt_off, fnt_size), _read(f, fat_off, fat_size)
    files = {}

    def walk(directory: int, prefix: str, depth: int) -> None:
        if depth > 16:
            raise RomError("the ROM's file names go round in circles")
        p, file_id = struct.unpack_from("<IH", fnt, (directory & 0xFFF) * 8)
        while fnt[p]:
            kind, n = fnt[p], fnt[p] & 0x7F
            name = fnt[p + 1:p + 1 + n].decode("latin-1")
            p += 1 + n
            if kind & 0x80:
                walk(struct.unpack_from("<H", fnt, p)[0], prefix + name + "/", depth + 1)
                p += 2
            else:
                files[prefix + name] = struct.unpack_from("<II", fat, file_id * 8)
                file_id += 1

    try:
        walk(0xF000, "", 0)
    except (struct.error, IndexError) as e:
        raise RomError("the ROM's file table cannot be read") from e
    return files


def narc_members(f, start: int) -> list[tuple[int, int]]:
    """Where each file of the NARC archive at `start` starts and ends in the ROM."""
    head = _read(f, start, 16)
    if head[:4] != b"NARC":
        raise RomError("not a NARC archive")
    btaf_off = start + struct.unpack_from("<H", head, 12)[0]
    btaf = _read(f, btaf_off, 12)
    btaf_size, count = struct.unpack_from("<IH", btaf, 4)
    table = _read(f, btaf_off + 12, count * 8)
    btnf_off = btaf_off + btaf_size
    btnf = _read(f, btnf_off, 8)
    gmif_off = btnf_off + struct.unpack_from("<I", btnf, 4)[0]
    if btaf[:4] != b"BTAF" or btnf[:4] != b"BTNF" or _read(f, gmif_off, 4) != b"GMIF":
        raise RomError("a NARC archive that cannot be read")
    base = gmif_off + 8
    return [(base + a, base + b) for a, b in struct.iter_unpack("<II", table)]


class Terrain:
    """The outdoors of one game: its grid of maps and which of its tiles can be walked on."""

    def __init__(self, width: int, height: int, cells: list, walkable: bytearray, walks: bool = True):
        self.width, self.height = width, height  # in maps
        self.cells = cells                       # each map's header ID, as the games send them (EMPTY: no land)
        self.walkable = walkable                 # one byte a tile, row after row, across the whole grid
        self.walks = walks                       # whether a walk's steps can be counted on it (not Black 2's)

    def matches(self, matrix: dict) -> bool:
        """Whether a game's grid (Room.matrix) is this one: the same game's outdoors."""
        return matrix["w"] == self.width and matrix["h"] == self.height and matrix["cells"] == self.cells

    def distances(self, x: int, z: int, limit: int) -> dict[int, int]:
        """The steps from (x, z) to each tile within `limit` of it, by the shortest walk round
        walls and water (by tile index: z * width in tiles + x)."""
        tiles_x, tiles_z = self.width * TILES, self.height * TILES
        if not (0 <= x < tiles_x and 0 <= z < tiles_z):
            return {}
        start = z * tiles_x + x
        seen = {start: 0}
        todo = deque([start])
        while todo:
            i = todo.popleft()
            d = seen[i]
            if d >= limit:
                continue
            tx = i % tiles_x
            for j, ok in ((i - 1, tx > 0), (i + 1, tx < tiles_x - 1), (i - tiles_x, i >= tiles_x),
                          (i + tiles_x, i + tiles_x < tiles_x * tiles_z)):
                if ok and j not in seen and self.walkable[j]:
                    seen[j] = d + 1
                    todo.append(j)
        return seen


def load(path) -> tuple[str, Terrain]:
    """The game code of the ROM at `path` and its outdoors."""
    with open(path, "rb") as f:
        code = _read(f, 0x0C, 4).decode("latin-1")
        fmt = FORMATS.get(base_key(code))
        if fmt is None:
            raise RomError("no terrain for this game (%s)" % code)
        files = rom_files(f)
        if fmt["matrix"] not in files or fmt["land"] not in files:
            raise RomError("the map files are missing")
        start, end = narc_members(f, files[fmt["matrix"]][0])[0]
        data = _read(f, start, end - start)
        if fmt.get("gen") == 5:
            return code, _gen5(f, data, narc_members(f, files[fmt["land"]][0]))
        try:
            width, height, has_headers, has_altitudes, prefix = data[:5]
            n = width * height
            p = 5 + prefix
            headers = list(struct.unpack_from("<%dH" % n, data, p)) if has_headers else [0] * n
            p += (2 * n if has_headers else 0) + (n if has_altitudes else 0)
            land = struct.unpack_from("<%dH" % n, data, p)
        except (struct.error, ValueError) as e:
            raise RomError("the outdoors' grid cannot be read") from e
        lands = narc_members(f, files[fmt["land"]][0])
        tiles_x = width * TILES
        walkable = bytearray(tiles_x * height * TILES)
        attributes = {}
        for cell, land_id in enumerate(land):
            if land_id == EMPTY:
                continue
            if land_id >= len(lands):
                raise RomError("a map with no land data")
            if land_id not in attributes:
                at = lands[land_id][0] + ATTRIBUTES_OFFSET
                if fmt["sound"]:
                    magic, length = struct.unpack("<HH", _read(f, at, 4))
                    at += 4 + (length if magic == SOUND_BLOCK else 0)
                attributes[land_id] = struct.unpack("<1024H", _read(f, at, ATTRIBUTES_SIZE))
            ox, oz = cell % width * TILES, cell // width * TILES
            for t, a in enumerate(attributes[land_id]):
                if not a & COLLISION and a & BEHAVIOUR not in fmt["water"]:
                    walkable[(oz + t // TILES) * tiles_x + ox + t % TILES] = 1
    cells = [EMPTY if land[i] == EMPTY else headers[i] for i in range(n)]
    return code, Terrain(width, height, cells, walkable)


def _gen5(f, data: bytes, lands: list) -> Terrain:
    """Black 2's or White 2's outdoors, from its matrix (`data`) and its maps' files (`lands`). Its
    cells as the game sends them (frontend/mp_gen5.h, ReadMatrix): each map's zone."""
    try:
        has_zones, _, width, height = struct.unpack_from("<4H", data)
        n = width * height
        maps = struct.unpack_from("<%dI" % n, data, 8)
        zones = struct.unpack_from("<%dI" % n, data, 8 + 4 * n) if has_zones else (EMPTY,) * n
    except struct.error as e:
        raise RomError("the outdoors' grid cannot be read") from e
    tiles_x = width * TILES
    walkable = bytearray(tiles_x * height * TILES)
    tiles = {}
    for cell, map_id in enumerate(maps):
        if map_id == NO_MAP:
            continue
        if map_id >= len(lands):
            raise RomError("a map with no land data")
        if map_id not in tiles:
            start, end = lands[map_id]
            tiles[map_id] = _gen5_walkable(_read(f, start, end - start))
        ox, oz = cell % width * TILES, cell // width * TILES
        for t, ok in enumerate(tiles[map_id]):
            if ok:
                walkable[(oz + t // TILES) * tiles_x + ox + t % TILES] = 1
    cells = [EMPTY if m == NO_MAP else z & 0xFFFF for m, z in zip(maps, zones)]
    land = Terrain(width, height, cells, walkable, walks=False)
    for piece in _pieces(land):
        if len(piece) < SPECK:
            for i in piece:
                walkable[i] = 0
    return land


def _pieces(land: Terrain) -> list:
    """The walkable ground in pieces, each the tiles (by index) a walk joins."""
    seen, pieces = bytearray(len(land.walkable)), []
    for i, ok in enumerate(land.walkable):
        if ok and not seen[i]:
            seen[i] = 1
            piece = list(land.distances(i % (land.width * TILES), i // (land.width * TILES), len(land.walkable)))
            for j in piece:
                seen[j] = 1
            pieces.append(piece)
    return pieces


def _gen5_walkable(chunk: bytes) -> list:
    """Which of a Black 2 or White 2 map's tiles can be walked on: on one of its layers at least (a
    bridge over water), a tile of some class, neither a wall nor water."""
    layers = LAYERS.get(chunk[:2])
    if layers is None:
        raise RomError("a map of an unknown kind")
    ok = [False] * (TILES * TILES)
    if not layers:
        return ok
    try:
        starts = struct.unpack_from("<%dI" % (layers + 1), chunk, 8)
        for start in starts[:-1]:
            if struct.unpack_from("<HH", chunk, start) != (TILES, TILES):
                raise RomError("a map that is not %d tiles square" % TILES)
            for t, (_, _, kind) in enumerate(struct.iter_unpack("<HHI", chunk[start + 4:start + 4 + 8 * TILES * TILES])):
                kind &= 0x7FFFFFFF
                if kind & 0xFFFF not in NO_CLASS and not kind >> 16 & BLOCKED:
                    ok[t] = True
    except struct.error as e:
        raise RomError("a map's terrain cannot be read") from e
    return ok


class Library:
    """The organiser's ROMs (one file, or a folder of them), each game's outdoors read the first
    time a room of that game needs it. A ROM in another language does for the same game."""

    def __init__(self, path: str | None = None, log=print):
        self.roms: dict[str, Path] = {}
        self.loaded: dict[str, Terrain | None] = {}
        self.log = log
        if not path:
            return
        found = sorted(Path(path).glob("*.nds")) if Path(path).is_dir() else [Path(path)]
        for rom in found:
            try:
                with open(rom, "rb") as f:
                    self.roms.setdefault(_read(f, 0x0C, 4).decode("latin-1"), rom)
            except (OSError, RomError) as e:
                self.log("[pokerace] %s: %s" % (rom.name, e))

    def get(self, game: str | None) -> Terrain | None:
        if not game or games.family_key(game) not in GAMES:
            return None
        # (Its own ROM, or another of its pair's: HeartGold's maps are SoulSilver's.)
        rom = self.roms.get(game) or next((p for c, p in self.roms.items() if base_key(c) == games.family_key(game)), None)
        if rom is None:
            return None
        if game not in self.loaded:
            try:
                self.loaded[game] = load(rom)[1]
            except (OSError, RomError) as e:
                self.log("[pokerace] %s: %s (event tiles go by whole maps)" % (rom.name, e))
                self.loaded[game] = None
        return self.loaded[game]


def spots(land: Terrain | None, matrix: dict, start: tuple, steps: int, headers: set) -> list[tuple[int, int]]:
    """The tiles of towns and routes (`headers`) a player at `start` can get to within `steps`,
    and no nearer than NEAREST_STEPS. With the game's terrain, by the shortest walk; without it,
    by whole maps (each map's tiles all count, its walls and water too); with a terrain whose walks
    cannot be counted (Terrain.walks), by whole maps but on its walkable ground only."""
    w, h, cells = matrix["w"], matrix["h"], matrix["cells"]
    tiles_x = w * TILES
    if land is not None and land.walks:
        return [(i % tiles_x, i // tiles_x) for i, d in land.distances(start[0], start[1], steps).items()
                if d >= NEAREST_STEPS and cells[i // tiles_x // TILES * w + i % tiles_x // TILES] in headers]
    sx, sz = start
    if not (0 <= sx < tiles_x and 0 <= sz < h * TILES):
        return []
    first = sz // TILES * w + sx // TILES
    reached = {first: 0}
    todo = deque([first])
    while todo:
        c = todo.popleft()
        if reached[c] >= steps // TILES:
            continue
        cx = c % w
        for n, ok in ((c - 1, cx > 0), (c + 1, cx < w - 1), (c - w, c >= w), (c + w, c + w < w * h)):
            if ok and n not in reached and cells[n] != EMPTY:
                reached[n] = reached[c] + 1
                todo.append(n)
    return [(c % w * TILES + tx, c // w * TILES + tz) for c in reached if cells[c] in headers
            for tz in range(TILES) for tx in range(TILES)
            if max(abs(c % w * TILES + tx - sx), abs(c // w * TILES + tz - sz)) >= NEAREST_STEPS
            and (land is None or land.walkable[(c // w * TILES + tz) * tiles_x + c % w * TILES + tx])]
