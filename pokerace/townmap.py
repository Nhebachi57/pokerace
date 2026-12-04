"""The game's own Town Map, drawn from the organiser's ROM for the race pages: no image to send and
no calibration to do (the relay never keeps or sends anything else of the ROM). Platinum's,
HeartGold and SoulSilver's Pokegear map (render_hgss), and the fifth generation's (render_bw2: Black 2
and White 2's, and Black and White's, the same in another archive).

Platinum's Town Map (pokeplatinum, src/applications/town_map): the top screen's picture is two
tilemaps over one set of 4-bit tiles and one palette, all in graphic/tmap_gra.narc
(res/graphics/town_map/town_map_graphics.order), and the game puts the map block (x, z) of the
outdoors' grid at TOWN_MAP_GRID_X/Y (include/applications/town_map/defs.h): 7 pixels a block.
"""
from __future__ import annotations

import struct
import zlib

import terrain

GAMES = ("CPU", "IPK", "IRB", "IRE")  # Platinum; HeartGold and SoulSilver; Black and White; Black 2 and White 2
ARCHIVE = "graphic/tmap_gra.narc"
PALETTE, TILES, BACKGROUND, MAP = 0, 19, 22, 24  # the archive's members
SCREEN_W, SCREEN_H = 256, 192
CROP = (20, 0, 236, 168)       # the map without the screen's frame and the bar below it
SCALE = 4                      # pixels made bigger (sharp, not blurred) for the race pages
BLOCK_PIXELS = 7               # a map block (32 by 32 tiles) on the Town Map
# Where a block's middle falls on the screen: x as the game's own offset (25), y as measured on
# the picture (the middle of the routes' paths, 1.5 pixels above the game's sprite offset of -34).
BLOCK_MIDDLE = (25.0, -35.5)
# The race pages' calibration (pixel = a * tile + b on the PNG, as web/map.js wants it).
_a = SCALE * BLOCK_PIXELS / terrain.TILES
CALIBRATION = {"ax": _a, "bx": SCALE * (BLOCK_MIDDLE[0] - BLOCK_PIXELS / 2 - CROP[0]),
               "az": _a, "bz": SCALE * (BLOCK_MIDDLE[1] - BLOCK_PIXELS / 2 - CROP[1])}

# HeartGold and SoulSilver's Pokegear map (pokeheartgold, src/application/pokegear/map): one
# 256-colour tilemap of Johto and Kanto, 47 by 20 tiles of its screen, in application/pokegear/map/
# pgmap_gra.narc (a/1/4/4); a block (x, z) of the outdoors' grid is its tile (x, z + 2) (fly_map.c).
HGSS_ARCHIVE = "a/1/4/4"
HGSS_TILES, HGSS_SCREEN, HGSS_PALETTE = 10, 11, 20  # (the palette: the first of the map's six skins)
HGSS_MAP = (47, 20)            # its tiles across and down
HGSS_TOP = 2                   # the tiles above the outdoors' first row of blocks

# Black 2 and White 2's Town Map (pokebw2, src/ov144/townmap_grh.c): two 256-colour layers, each tile
# with one of 16 palettes of 256 colours (extended palettes), in a/0/8/4: the land below (BG3), the
# routes and towns above (BG2), 21 tiles down above the touch screen's buttons. It is a diagram, not
# drawn to the grid's scale: each of its places (a/0/8/5, tools/data/town_map_data.py: 27 u16s,
# TOWNMAP_PARAM_*) is a zone and a line, from its hit start to its hit end, and the game puts its
# player at the zone's place. So the pages put a zone's blocks along its line (zones), and only a zone
# without a place (Route 10) by the straight fit of the places' points on the grid (CALIBRATIONS).
BW2_ARCHIVE, BW2_PLACES = "a/0/8/4", "a/0/8/5"
BW2_PALETTE, BW2_LAYERS = 0, ((7, 16), (5, 17))  # each layer's tiles and screen, the lower first
BW2_MAP = (32, 21)             # its tiles across and down
PLACE = struct.Struct("<27H")
PLACE_ZONE, PLACE_HIT = 0, slice(6, 10)  # (hit start x, y, hit end x, y)
# Black and White's Town Map is the same (aletheia, src/game/ov072/townmap_grh.c: the same members for
# the palette, both layers' tiles and screens; townmap.c: the same 27 u16s a place, the zone first and
# the hit line in 6 to 9), one archive further on: archive 0x55, a/0/8/5, and its places 0x56, a/0/8/6.
# Each pair's archives of the picture and of its places.
DIAGRAMS = {"IRE": (BW2_ARCHIVE, BW2_PLACES), "IRB": ("a/0/8/5", "a/0/8/6")}

CALIBRATIONS = {"CPU": CALIBRATION,
                "IPK": {"ax": SCALE * 8 / terrain.TILES, "bx": 0, "az": SCALE * 8 / terrain.TILES, "bz": SCALE * 8 * HGSS_TOP},
                "IRE": {"ax": SCALE * 0.2834, "bx": SCALE * 11.25, "az": SCALE * 0.1903, "bz": SCALE * 8.93}}
# (Black and White's: Black 2's fit until it is measured on their map. It places only a zone with no
# place of its own on the map; the others go along their lines.)
CALIBRATIONS["IRB"] = CALIBRATIONS["IRE"]


def palette(nclr: bytes) -> list[tuple[int, int, int]]:
    """An NCLR's colours (15-bit, made 8-bit)."""
    size, offset = struct.unpack_from("<II", nclr, 0x20)
    start = 0x18 + offset
    colours = []
    for i in range(min(size, len(nclr) - start) // 2):
        c, = struct.unpack_from("<H", nclr, start + 2 * i)
        colours.append(tuple((c >> shift & 31) * 255 // 31 for shift in (0, 5, 10)))
    return colours


def tiles(ncgr: bytes, depth_wanted: int = 3) -> bytes:
    """An NCGR's tiles: 4-bit ones (depth 3), 32 bytes each, or 8-bit ones (4), 64 bytes each."""
    depth, = struct.unpack_from("<I", ncgr, 0x1C)
    size, offset = struct.unpack_from("<II", ncgr, 0x28)
    if depth != depth_wanted:
        raise terrain.RomError("the Town Map's tiles are not the expected ones")
    return ncgr[0x18 + offset:0x18 + offset + size]


def screen(nscr: bytes) -> tuple[int, list[int]]:
    """An NSCR's width in tiles and its entries (tile, flips, palette)."""
    width, = struct.unpack_from("<H", nscr, 0x18)
    size, = struct.unpack_from("<I", nscr, 0x20)
    return width // 8, list(struct.unpack_from("<%dH" % (size // 2), nscr, 0x24))


def compose(colours: list, chars: bytes, layers: list) -> list[list[tuple]]:
    """The screen's picture, the layers drawn one over the other (colour 0 of the upper ones is
    see-through), as rows of colours."""
    picture = [[colours[0] if colours else (0, 0, 0)] * SCREEN_W for _ in range(SCREEN_H)]
    for n, (columns, entries) in enumerate(layers):
        for i, entry in enumerate(entries):
            left, top = (i % columns) * 8, (i // columns) * 8
            tile, hflip, vflip, pal = entry & 0x3FF, entry >> 10 & 1, entry >> 11 & 1, entry >> 12
            if left >= SCREEN_W or top >= SCREEN_H or (tile + 1) * 32 > len(chars):
                continue
            for y in range(8):
                row = chars[tile * 32 + (7 - y if vflip else y) * 4:][:4]
                for x in range(8):
                    sx = 7 - x if hflip else x
                    value = row[sx // 2] >> 4 if sx & 1 else row[sx // 2] & 15
                    if (value or n == 0) and pal * 16 + value < len(colours):
                        picture[top + y][left + x] = colours[pal * 16 + value]
    return picture


def png(picture: list[list[tuple]], crop: tuple = CROP, scale: int = SCALE) -> bytes:
    """Part of a picture as an RGB PNG (RGBA: its colours have 4 parts), each pixel made a
    `scale` by `scale` square."""
    x0, y0, x1, y1 = crop
    kind = 6 if len(picture[y0][x0]) == 4 else 2
    rows = []
    for row in picture[y0:y1]:
        line = b"\0" + b"".join(bytes(p) * scale for p in row[x0:x1])
        rows += [line] * scale
    chunk = lambda kind, data: (struct.pack(">I", len(data)) + kind + data
                                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    head = struct.pack(">IIBBBBB", (x1 - x0) * scale, (y1 - y0) * scale, 8, kind, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")


def compose256(colours: list, chars: bytes, columns: int, entries: list, size: tuple,
               under: list | None = None, extended: bool = False) -> list[list[tuple]]:
    """A 256-colour screen's top left `size` tiles (across, down), as rows of colours: over `under`, if
    given, with its colour 0 see-through. `extended`: each tile has one of 16 palettes of 256 colours."""
    w, h = size
    picture = under or [[colours[0] if colours else (0, 0, 0)] * (w * 8) for _ in range(h * 8)]
    for ty in range(h):
        for tx in range(w):
            entry = entries[ty * columns + tx]
            tile, hflip, vflip = entry & 0x3FF, entry >> 10 & 1, entry >> 11 & 1
            first = (entry >> 12) * 256 if extended else 0
            if (tile + 1) * 64 > len(chars):
                continue
            for y in range(8):
                row = chars[tile * 64 + (7 - y if vflip else y) * 8:][:8]
                for x in range(8):
                    value = row[7 - x if hflip else x]
                    if under is not None and not value:
                        continue
                    index = first + value if value else 0  # (colour 0: the backdrop)
                    if index < len(colours):
                        picture[ty * 8 + y][tx * 8 + x] = colours[index]
    return picture


def render_hgss(f, files: dict) -> bytes:
    """HeartGold and SoulSilver's Pokegear map, Johto and Kanto, as a PNG placed by CALIBRATIONS."""
    if HGSS_ARCHIVE not in files:
        raise terrain.RomError("no Pokegear map in this ROM")
    members = terrain.narc_members(f, files[HGSS_ARCHIVE][0])
    if len(members) <= HGSS_PALETTE:
        raise terrain.RomError("the Pokegear map's archive is not HeartGold's")
    get = lambda i: terrain._read(f, members[i][0], members[i][1] - members[i][0])
    try:
        columns, entries = screen(get(HGSS_SCREEN))
        picture = compose256(palette(get(HGSS_PALETTE)), tiles(get(HGSS_TILES), 4), columns, entries, HGSS_MAP)
    except (struct.error, IndexError, ValueError) as e:
        raise terrain.RomError("the Pokegear map cannot be read") from e
    return png(picture, (0, 0, HGSS_MAP[0] * 8, HGSS_MAP[1] * 8))


def render_bw2(f, files: dict, archive: str = BW2_ARCHIVE) -> bytes:
    """Black 2 and White 2's Town Map (or Black and White's, from their `archive`), Unova, as a PNG
    placed by its places' lines (zones)."""
    if archive not in files:
        raise terrain.RomError("no Town Map in this ROM")
    members = terrain.narc_members(f, files[archive][0])
    if len(members) <= max(max(layer) for layer in BW2_LAYERS):
        raise terrain.RomError("the Town Map's archive is not a fifth generation one")
    get = lambda i: terrain._read(f, members[i][0], members[i][1] - members[i][0])
    try:
        colours, picture = palette(get(BW2_PALETTE)), None
        for chars, scr in BW2_LAYERS:
            columns, entries = screen(get(scr))
            picture = compose256(colours, tiles(get(chars), 4), columns, entries, BW2_MAP, picture, extended=True)
    except (struct.error, IndexError, ValueError) as e:
        raise terrain.RomError("the Town Map cannot be read") from e
    return png(picture, (0, 0, BW2_MAP[0] * 8, BW2_MAP[1] * 8))


def zones(path) -> dict:
    """The fifth generation's places on their Town Map (DIAGRAMS): each zone's line, from its hit start
    to its hit end, in the PNG's pixels. {} for the other games, whose maps go by CALIBRATIONS alone."""
    with open(path, "rb") as f:
        code = terrain._read(f, 0x0C, 4).decode("latin-1")
        key = terrain.games.family_key(code)
        if key not in DIAGRAMS:
            return {}
        places = DIAGRAMS[key][1]
        files = terrain.rom_files(f)
        members = terrain.narc_members(f, files[places][0]) if places in files else []
        if not members:
            raise terrain.RomError("no Town Map places in this ROM")
        data = terrain._read(f, members[0][0], members[0][1] - members[0][0])
    return {str(p[PLACE_ZONE]): [SCALE * v for v in p[PLACE_HIT]]
            for p in PLACE.iter_unpack(data[:len(data) - len(data) % PLACE.size])}


def render(path) -> bytes:
    """The Town Map of the ROM at `path`, as a PNG placed by its pair's CALIBRATIONS."""
    with open(path, "rb") as f:
        code = terrain._read(f, 0x0C, 4).decode("latin-1")
        files = terrain.rom_files(f)
        if terrain.games.family_key(code) == "IPK":
            return render_hgss(f, files)
        if terrain.games.family_key(code) in DIAGRAMS:
            return render_bw2(f, files, DIAGRAMS[terrain.games.family_key(code)][0])
        if ARCHIVE not in files:
            raise terrain.RomError("no Town Map in this ROM")
        members = terrain.narc_members(f, files[ARCHIVE][0])
        if len(members) <= MAP:
            raise terrain.RomError("the Town Map's archive is not Platinum's")
        get = lambda i: terrain._read(f, members[i][0], members[i][1] - members[i][0])
        try:
            picture = compose(palette(get(PALETTE)), tiles(get(TILES)), [screen(get(BACKGROUND)), screen(get(MAP))])
        except (struct.error, IndexError, ValueError) as e:
            raise terrain.RomError("the Town Map cannot be read") from e
    return png(picture)
