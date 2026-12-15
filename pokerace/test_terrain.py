"""Tests for reading where the players can walk: python -m unittest discover pokerace

The ROMs here are made up, a few hundred bytes with the two map files in the places Platinum
has them: no game data.
"""
import random
import struct
import tempfile
import unittest
from pathlib import Path

import race as race_mod
import server as relay
import terrain

ROUTE = 342
WALL, WATER_SEA = 0x8000, 0x15


def narc(members: list) -> bytes:
    fat = b"".join(struct.pack("<II", sum(map(len, members[:i])), sum(map(len, members[:i + 1]))) for i in range(len(members)))
    btaf = b"BTAF" + struct.pack("<IHH", 12 + len(fat), len(members), 0) + fat
    btnf = b"BTNF" + struct.pack("<I", 16) + struct.pack("<IHH", 4, 0, 1)
    gmif = b"GMIF" + struct.pack("<I", 8 + sum(map(len, members))) + b"".join(members)
    body = btaf + btnf + gmif
    return b"NARC" + struct.pack("<HHIHH", 0xFFFE, 0x0100, 16 + len(body), 16, 3) + body


def rom(code: str, width: int, headers: list, land_ids: list, lands: list) -> bytes:
    """A ROM holding fielddata/mapmatrix/map_matrix.narc (file 0) and fielddata/land_data/land_data.narc (file 1)."""
    matrix = bytes([width, len(headers) // width, 1, 0, 0]) + struct.pack("<%dH" % len(headers), *headers) \
        + struct.pack("<%dH" % len(land_ids), *land_ids)
    land_files = [struct.pack("<IIII", 0x800, 0, 0, 0) + struct.pack("<1024H", *attrs) for attrs in lands]
    files = [narc([matrix + b"\xff" * (-len(matrix) % 4)]), narc(land_files)]

    subs = [entry("fielddata", 0xF001) + b"\0", entry("mapmatrix", 0xF002) + entry("land_data", 0xF003) + b"\0",
            entry("map_matrix.narc") + b"\0", entry("land_data.narc") + b"\0"]
    return nds(code, subs, [0, 0, 0, 1], files)


def entry(name: str, sub: int | None = None) -> bytes:
    return bytes([len(name) | (0x80 if sub else 0)]) + name.encode() + (struct.pack("<H", sub) if sub else b"")


def nds(code: str, subs: list, firsts: list, files: list) -> bytes:
    """A ROM of two files: its directories' entries (`subs`, the root's first), each one's first file."""
    offset, table = len(subs) * 8, b""
    for i, sub in enumerate(subs):
        table += struct.pack("<IHH", offset, firsts[i], len(subs) if i == 0 else 0xF000)
        offset += len(sub)
    fnt = table + b"".join(subs)
    fnt_off = 0x200
    fat_off = fnt_off + len(fnt) + (-len(fnt) % 4)
    data_off = fat_off + 16
    fat = struct.pack("<II", data_off, data_off + len(files[0])) + \
        struct.pack("<II", data_off + len(files[0]), data_off + len(files[0]) + len(files[1]))
    header = bytearray(0x200)
    header[0x0C:0x10] = code.encode()
    struct.pack_into("<IIII", header, 0x40, fnt_off, len(fnt), fat_off, len(fat))
    return bytes(header) + fnt + b"\0" * (-len(fnt) % 4) + fat + files[0] + files[1]


def gen5_map(kind: bytes, layers: list) -> bytes:
    """A Black 2 map's file: its kind, then from byte 8 its layers' offsets; each layer 32 by 32 tile types."""
    body = [struct.pack("<HH", 32, 32) + b"".join(struct.pack("<HHI", 0, 0, t) for t in tiles) for tiles in layers]
    start = 8 + 4 * (len(layers) + 1)
    offsets = [start + sum(map(len, body[:i])) for i in range(len(body) + 1)]
    return kind + b"\0" * 6 + struct.pack("<%dI" % len(offsets), *offsets) + b"".join(body)


GROUND, WALL5, SEA5, NONE5 = 0x00800000, 0x00810001, 0x0016003F, 0x000100FE


def black2() -> bytes:
    """Black 2: two cells, a map with a bridge's layer [map 0, nothing], and its maps a/0/0/8, its matrices a/0/0/9."""
    ground = [GROUND] * 1024
    for z in range(31):
        ground[z * 32 + 10] = WALL5
    ground[3 * 32 + 3] = ground[5 * 32 + 5] = SEA5
    for x, z in ((19, 20), (21, 20), (20, 19), (20, 21)):  # (a tile walled in: a speck, no event tile on it)
        ground[z * 32 + x] = WALL5
    bridge = [NONE5] * 1024
    bridge[3 * 32 + 3] = GROUND | 0x80000000  # (the top bit is not the tile's: map_terrain_data.py's "diagonal")
    matrix = struct.pack("<4H", 1, 0, 2, 1) + struct.pack("<4I", 0, terrain.NO_MAP, 340, terrain.NO_MAP)
    files = [narc([gen5_map(b"GC", [ground, bridge])]), narc([matrix])]
    subs = [entry("a", 0xF001) + b"\0", entry("0", 0xF002) + b"\0", entry("0", 0xF003) + b"\0", entry("8") + entry("9") + b"\0"]
    return nds("IREO", subs, [0, 0, 0, 0], files)


def walled() -> list:
    """A map with a wall down x = 10 (open at z = 31 only) and the sea at (3, 3)."""
    attrs = [0] * 1024
    for z in range(31):
        attrs[z * 32 + 10] = WALL | 0x02
    attrs[3 * 32 + 3] = WATER_SEA
    return attrs


def platinum() -> bytes:
    """Two maps side by side over two empty cells: [route, route] over [nothing, nothing]."""
    return rom("CPUE", 2, [ROUTE, ROUTE, 0, 0], [0, 0, 0xFFFF, 0xFFFF], [walled()])


class TerrainTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "platinum.nds"
        self.path.write_bytes(platinum())

    def test_walls_and_water_are_not_walked_on(self):
        code, land = terrain.load(self.path)
        self.assertEqual((code, land.width, land.height), ("CPUE", 2, 2))
        self.assertEqual(land.cells, [ROUTE, ROUTE, terrain.EMPTY, terrain.EMPTY])
        tiles_x = 64
        self.assertEqual(land.walkable[5 * tiles_x + 10], 0)      # the wall
        self.assertEqual(land.walkable[3 * tiles_x + 3], 0)       # the sea
        self.assertEqual(land.walkable[5 * tiles_x + 5], 1)
        self.assertEqual(land.walkable[40 * tiles_x + 5], 0)      # no land

    def test_black_2s_walls_water_and_bridges(self):
        path = Path(self.dir.name) / "black2.nds"
        path.write_bytes(black2())
        code, land = terrain.load(path)
        self.assertEqual((code, land.width, land.height, land.cells), ("IREO", 2, 1, [340, terrain.EMPTY]))
        walk = lambda x, z: land.walkable[z * 64 + x]
        self.assertEqual([walk(0, 0), walk(10, 0), walk(10, 31), walk(5, 5), walk(3, 3), walk(40, 0), walk(20, 20)],
                         [1, 0, 1, 0, 1, 0, 0])
        # Its walks go by whole maps (its stairs are walls), its tiles on its walkable ground only.
        self.assertFalse(land.walks)
        spots = terrain.spots(land, {"w": 2, "h": 1, "cells": land.cells}, (0, 0), 64, {340})
        self.assertTrue(spots and all(walk(x, z) for x, z in spots))
        self.assertIn((12, 5), spots)  # (beyond the wall: by whole maps)
        self.assertEqual(terrain.Library(str(path)).get("IRDO").cells, land.cells)  # (White 2: the same maps)
        for kind, walkable in ((b"NG", 0), (b"ZZ", None)):
            path.write_bytes(black2().replace(b"GC\0\0", kind + b"\0\0", 1))
            if walkable is None:
                with self.assertRaises(terrain.RomError):
                    terrain.load(path)
            else:
                self.assertEqual(sum(terrain.load(path)[1].walkable), walkable)

    def test_a_hacks_rom_gives_its_games_maps(self):
        # (Boundless Black 2, IMWE: its players' games say Black 2, IREO.)
        self.assertEqual(terrain.base_key("IMWE"), "IRE")
        self.assertEqual(terrain.base_key("IPGE"), "IPK")
        lib = terrain.Library(log=lambda text: None)
        lib.roms["IMWE"] = Path("hack.nds")
        loaded = []
        real = terrain.load
        terrain.load = lambda path: (loaded.append(path), ("IMWE", "land"))[1]
        try:
            self.assertEqual(lib.get("IREO"), "land")
            self.assertIsNone(lib.get("CPUE"))
        finally:
            terrain.load = real
        self.assertEqual(loaded, [Path("hack.nds")])

    def test_the_shortest_walk_goes_round_the_wall(self):
        _, land = terrain.load(self.path)
        d = land.distances(5, 5, 200)
        self.assertEqual(d[5 * 64 + 15], 10 + 2 * (31 - 5))      # down to the gap and back up
        self.assertNotIn(3 * 64 + 3, d)
        self.assertEqual(max(land.distances(5, 5, 20).values()), 20)
        self.assertEqual(land.distances(-1, 5, 20), {})

    def test_spots_are_within_reach_and_not_too_near(self):
        _, land = terrain.load(self.path)
        matrix = {"w": 2, "h": 2, "cells": land.cells}
        self.assertTrue(land.matches(matrix))
        spots = terrain.spots(land, matrix, (5, 5), 30, {ROUTE})
        distances = land.distances(5, 5, 30)
        self.assertTrue(spots)
        for x, z in spots:
            self.assertTrue(land.walkable[z * 64 + x])
            self.assertTrue(terrain.NEAREST_STEPS <= distances[z * 64 + x] <= 30)
            self.assertLess(x, 10)                                 # past the wall is too far
        self.assertEqual(terrain.spots(land, matrix, (5, 5), 30, set()), [])

    def test_the_library_finds_the_game_in_a_folder(self):
        (Path(self.dir.name) / "notes.txt").write_text("not a ROM")
        (Path(self.dir.name) / "heartgold.nds").write_bytes(b"\0" * 12 + b"IPKE" + b"\0" * 0x1F0)
        (Path(self.dir.name) / "broken.nds").write_bytes(b"\0" * 12 + b"CPUF")
        logs = []
        lib = terrain.Library(self.dir.name, log=logs.append)
        self.assertIsNotNone(lib.get("CPUE"))
        self.assertIsNone(lib.get("IPKE"))                         # (a ROM with no map files: not read)
        self.assertIsNone(lib.get(None))
        self.assertIsNone(lib.get("CPUF"))                         # its own ROM, cut short
        self.assertTrue(any("broken.nds" in line for line in logs))
        self.assertIsNotNone(terrain.Library(str(self.path)).get("CPUS"))  # another language: the same maps

    def test_a_broken_rom_is_told(self):
        for data in (b"short", platinum()[:0x210]):
            with self.subTest(size=len(data)):
                self.path.write_bytes(data)
                with self.assertRaises(terrain.RomError):
                    terrain.load(self.path)


class HubTerrainTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        path = Path(self.dir.name) / "platinum.nds"
        path.write_bytes(platinum())
        self.hub = relay.Hub(rng=random.Random(5), walkable={ROUTE}, roms=terrain.Library(str(path)))
        self.a, _ = self.hub.join("RACE1", "SACHA", "CPUE")
        self.hub.set_matrix(self.a, {"mx": 0, "w": 2, "h": 2, "cells": [ROUTE, ROUTE, 0xFFFF, 0xFFFF]})
        self.hub.update(self.a, {"mx": 0, "x": 5, "z": 5})
        self.land = self.hub.roms.get("CPUE")

    def test_every_tile_can_be_walked_to(self):
        answer = self.hub.events_action("RACE1", "scatter", {"count": 10})
        self.assertEqual((answer["placed"], answer["terrain"]), (10, True))
        reach = self.land.distances(5, 5, answer["steps"])
        for t in self.hub.rooms["RACE1"].events.tiles:
            self.assertIn(t.z * 64 + t.x, reach)

    def test_a_player_indoors_counts_from_where_they_went_in(self):
        self.hub.update(self.a, {"mx": 3, "x": 2, "z": 9})
        self.hub.race_action("RACE1", "start")
        self.hub.race_action("RACE1", "pause")
        self.assertTrue(self.hub.events_action("RACE1", "scatter", {"count": 2})["terrain"])
        reach = self.land.distances(5, 5, int(race_mod.DEFAULT_MINUTES * 15))
        self.assertTrue(all(t.z * 64 + t.x in reach for t in self.hub.rooms["RACE1"].events.tiles))

    def test_another_games_grid_goes_by_whole_maps(self):
        self.hub.rooms["RACE1"].matrix = {"w": 2, "h": 2, "cells": [ROUTE, ROUTE, ROUTE, 0xFFFF]}
        self.assertFalse(self.hub.events_action("RACE1", "scatter", {"count": 2})["terrain"])


if __name__ == "__main__":
    unittest.main()
