"""The Pokemon's menu icons for the race pages' teams, from the organiser's own ROMs: one picture
of every species' icon (its first frame, the male's), COLUMNS to a row, species n in cell n, kept
as web/maps/<GAME>.icons.png beside the Town Maps (never in the repository: it is the game's art)."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import terrain
import townmap

sys.path.append(str(Path(__file__).resolve().parent.parent / "tools"))  # (last: never before pokerace's own)
from ndsrom import blz_decompress, NITROCODE  # noqa: E402  (the main program is compressed)

SIZE = 32     # an icon's width and height, in pixels
COLUMNS = 32  # icons in a row of the picture
ARCHIVES = {"CPU": "poketool/icongra/pl_poke_icon.narc", "IPK": "a/0/2/0", "IRB": "a/0/0/7", "IRE": "a/0/0/7",
            "IMW": "a/0/0/7"}  # (Pokemon Boundless Black 2: every species to the ninth generation)
# Where each icon's palette is said, found in the main program by its first entries: species 0,
# Bulbasaur to Venusaur, Charmander to Charizard, Squirtle, Wartortle, Blastoise, Caterpie,
# Metapod. Gen 4: a byte per icon; Gen 5: a byte per species, the male's palette in its low half.
GEN4_TABLE = bytes([0, 1, 1, 1, 0, 0, 0, 0, 2, 2, 1, 1])
GEN5_TABLE = bytes([0x00, 0x11, 0x11, 0x11, 0x00, 0x00, 0x00, 0x00, 0x22, 0x22, 0x11, 0x11])


def main_program(f) -> bytes:
    """The ROM's ARM9 main program, decompressed (as tools/ndsrom.py reads it)."""
    offset, _, ram, size = struct.unpack("<IIII", terrain._read(f, 0x20, 16))
    main = terrain._read(f, offset, size)
    params = main.find(struct.pack("<I", NITROCODE)) - 0x1C
    if params >= 0:
        end, = struct.unpack_from("<I", main, params + 0x14)
        if ram < end <= ram + len(main):
            return blz_decompress(main[:end - ram]) + main[end - ram:]
    return main


def palettes(main: bytes, count: int, fifth: bool) -> list[int]:
    """Each species' icon palette (0, 1 or 2), `count` of them."""
    start = main.find(GEN5_TABLE if fifth else GEN4_TABLE)
    if start < 0:
        raise terrain.RomError("the icons' palettes are not where they should be")
    table = main[start:start + count]
    return [b & 0xF for b in table] if fifth else list(table)


# Boundless Black 2's species from 710 on: a halfword each, the national number in its low 14 bits
# and the icon's palette in its top 2, found by its first nationals (Froakie's and Fennekin's lines).
# Their icons follow Black 2's own in the archive, in the same order (the hack's icon function, at
# 0x021FD0C0 in its 1.0.8: (species - 710 + 755) * 2).
HACK_FIRST, HACK_COUNT, HACK_ICONS = (656, 657, 658, 661, 662, 663), 376, 1510
NATIONAL_MAX = 1025  # (the hack's picture is numbered nationally, as its game tells the relay)


def hack_species(main: bytes) -> dict[int, tuple[int, int]]:
    """Each national species after Genesect: (its icon's member in the archive, its palette)."""
    for at in range(0, len(main) - 2 * HACK_COUNT + 1, 2):
        if all(struct.unpack_from("<H", main, at + 2 * i)[0] & 0x3FFF == n for i, n in enumerate(HACK_FIRST)):
            table = struct.unpack_from("<%dH" % HACK_COUNT, main, at)
            return {v & 0x3FFF: (HACK_ICONS + 2 * i, v >> 14) for i, v in enumerate(table)}
    raise terrain.RomError("the hack's species table is not where it should be")


def icon(ncgr: bytes, colours: list, pal: int) -> list[list[tuple]]:
    """An icon's first frame: 16 tiles of 8 by 8 four-bit pixels, row by row (the sprite's 1D
    layout), colour 0 see-through."""
    chars = townmap.tiles(ncgr)
    picture = [[(0, 0, 0, 0)] * SIZE for _ in range(SIZE)]
    for t in range(16):
        for y in range(8):
            for x in range(8):
                byte = chars[t * 32 + y * 4 + x // 2]
                value = byte >> 4 if x & 1 else byte & 15
                if value and pal * 16 + value < len(colours):
                    picture[t // 4 * 8 + y][t % 4 * 8 + x] = (*colours[pal * 16 + value], 255)
    return picture


def render(path, key: str) -> bytes:
    """The picture of every species' icon of one game, as a PNG."""
    fifth = key in ("IRB", "IRE", "IMW")
    with open(path, "rb") as f:
        files = terrain.rom_files(f)
        if ARCHIVES[key] not in files:
            raise terrain.RomError("no icons in this ROM")
        members = terrain.narc_members(f, files[ARCHIVES[key]][0])
        read = lambda i: terrain._read(f, members[i][0], members[i][1] - members[i][0])
        first = next(i for i in range(len(members)) if read(i)[:4] == b"RGCN")
        step = 2 if fifth else 1  # (Gen 5: the male's icon, then the female's when she has her own)
        count = (len(members) - first) // step
        colours = townmap.palette(read(0))
        main = main_program(f)
        pals = palettes(main, min(count, 650) if key == "IMW" else count, fifth)
        # (Cell n, species n's icon; the hack's cell n is the national n, its icon and palette its own.)
        cells = [(n, first + step * n, pals[n]) for n in range(len(pals))]
        if key == "IMW":
            cells += [(n, *hack) for n, hack in sorted(hack_species(main).items()) if n <= NATIONAL_MAX]
        rows = max(cell for cell, _, _ in cells) // COLUMNS + 1
        sheet = [[(0, 0, 0, 0)] * (COLUMNS * SIZE) for _ in range(rows * SIZE)]
        for cell, member, pal in cells:
            if member >= len(members) or (ncgr := read(member))[:4] != b"RGCN":
                continue
            top, left = cell // COLUMNS * SIZE, cell % COLUMNS * SIZE
            for y, row in enumerate(icon(ncgr, colours, pal)):
                sheet[top + y][left:left + SIZE] = row
    return townmap.png(sheet, (0, 0, COLUMNS * SIZE, rows * SIZE), 1)


def draw(roms: terrain.Library, directory: Path) -> list:
    """Each of the organiser's games' icons, kept as <GAME>.icons.png (drawn again only when its
    ROM is newer)."""
    import games
    done = []
    for code, rom in sorted(roms.roms.items()):
        key = games.family_key(code)  # (one picture for a pair: HeartGold's is SoulSilver's)
        if key not in ARCHIVES or key in done:
            continue
        out = directory / f"{key}.icons.png"
        try:
            if not out.exists() or out.stat().st_mtime < Path(rom).stat().st_mtime:
                directory.mkdir(exist_ok=True)
                out.write_bytes(render(rom, key))
            done.append(key)
        except (OSError, terrain.RomError, struct.error, IndexError) as e:
            print(f"[pokerace] {Path(rom).name}: no Pokemon icons ({e})", flush=True)
    return done
