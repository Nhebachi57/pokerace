"""Tests for the game's own Town Map behind the race pages: python -m unittest discover pokerace"""
import importlib.util
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import server as relay
import test_terrain as fake
import townmap

ROOT = Path(__file__).resolve().parents[1]
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


def nclr(colours):
    data = b"".join(struct.pack("<H", r // 8 | g // 8 << 5 | b // 8 << 10) for r, g, b in colours)
    return b"RLCN" + bytes(12) + b"TTLP" + struct.pack("<IHHIII", 0, 3, 0, 0, len(data), 0x10) + data


def ncgr(tiles):
    data = b"".join(tiles)
    return b"RGCN" + bytes(12) + b"RAHC" + struct.pack("<IHHIIIII", 0, 1, len(tiles), 3, 0, 0, len(data), 0x18) + data


def nscr(entries):
    data = struct.pack("<%dH" % len(entries), *entries)
    return b"RCSN" + bytes(12) + b"NRCS" + struct.pack("<IHHII", 0, 256, 192, 0, len(data)) + data


def ncgr8(tiles):
    """8-bit tiles (depth 4), 64 bytes each."""
    data = b"".join(tiles)
    return b"RGCN" + bytes(12) + b"RAHC" + struct.pack("<IHHIIIII", 0, 1, len(tiles), 4, 0, 0, len(data), 0x18) + data


def black2_map(code: str = "IREO", archives: tuple = ("4", "5")) -> bytes:
    """Black 2's Town Map, a/0/8/4 (palette 0; BG3's tiles 7 and screen 16 below, BG2's 5 and 17 above), and two
    of its places, a/0/8/5: zone 427 a line down, zone 5 a line across. (Black's: the same in a/0/8/5 and 6.)"""
    colours = [(0, 0, 0), (8, 8, 8), (8, 8, 8), GREEN] + [(8, 8, 8)] * 252 + [(0, 0, 0), (8, 8, 8), RED] + [(8, 8, 8)] * 253
    members = [b""] * 18
    members[0] = nclr(colours)
    members[7], members[16] = ncgr8([bytes(64), bytes([2]) + bytes(63)]), nscr([1 | 1 << 12] + [0] * 1023)  # palette 1
    members[5], members[17] = ncgr8([bytes(64), bytes([0, 3]) + bytes(62)]), nscr([1] + [0] * 1023)
    places = struct.pack("<27H", 427, 12, 33, 44, 33, 44, 10, 20, 10, 30, 8, *[0] * 16) \
        + struct.pack("<27H", 5, 12, 60, 60, 60, 60, 50, 60, 70, 60, 8, *[0] * 16)
    subs = [fake.entry("a", 0xF001) + b"\0", fake.entry("0", 0xF002) + b"\0", fake.entry("8", 0xF003) + b"\0",
            fake.entry(archives[0]) + fake.entry(archives[1]) + b"\0"]
    return fake.nds(code, subs, [0, 0, 0, 0], [fake.narc(members), fake.narc([places])])


def first_row(data: bytes) -> bytes:
    start = data.index(b"IDAT") + 4
    width, = struct.unpack(">I", data[16:20])
    return zlib.decompress(data[start:start + struct.unpack(">I", data[start - 8:start - 4])[0]])[1:1 + 3 * width]


class TownMapTest(unittest.TestCase):
    def test_the_layers_are_drawn_from_the_ds_files(self):
        colours = townmap.palette(nclr([(0, 0, 0), RED, GREEN] + [(8, 8, 8)] * 13 + [(0, 0, 0), BLUE]))
        self.assertEqual(colours[1:3], [(255, 0, 0), (0, 255, 0)])
        blank, dots = bytes(32), bytes([0x21]) + bytes(31)       # (row 0: pixel 0 is colour 1, pixel 1 colour 2)
        chars = townmap.tiles(ncgr([blank, dots]))
        under = townmap.screen(nscr([1 | 1 << 12] + [0] * 767))  # palette 1: pixel 0 is its colour 1, blue
        over = townmap.screen(nscr([1 | 1 << 10] + [0] * 767))   # flipped across: pixels 7 and 6
        picture = townmap.compose(colours, chars, [under, over])
        self.assertEqual(picture[0][:2], [BLUE, colours[16]])     # below, where the upper layer is see-through
        self.assertEqual(picture[0][6:8], [GREEN, RED])
        self.assertEqual((len(picture), len(picture[0])), (192, 256))
        with self.assertRaises(townmap.terrain.RomError):
            townmap.tiles(ncgr([blank]).replace(struct.pack("<I", 3), struct.pack("<I", 4), 1))  # 8-bit tiles

    def test_the_png_is_the_cropped_part_made_bigger(self):
        picture = [[(x % 256, y % 256, 7) for x in range(256)] for y in range(192)]
        data = townmap.png(picture, (20, 0, 30, 4), 3)
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (30, 12))
        start = data.index(b"IDAT") + 4
        rows = zlib.decompress(data[start:start + struct.unpack(">I", data[start - 8:start - 4])[0]])
        self.assertEqual(len(rows), 12 * (1 + 30 * 3))
        self.assertEqual(rows[1:7], bytes([20, 0, 7, 20, 0, 7]))   # each pixel three times

    def test_the_maps_fall_where_the_game_puts_them(self):
        # The middle of map block (x, z) is at 7 x + 25, 7 z - 35.5 on the screen (defs.h, measured).
        cal = townmap.CALIBRATION
        for x, z in ((0, 5), (12, 20), (29, 29)):
            tile_x, tile_z = 32 * x + 16, 32 * z + 16
            self.assertAlmostEqual(cal["ax"] * tile_x + cal["bx"], townmap.SCALE * (7 * x + 25 - townmap.CROP[0]))
            self.assertAlmostEqual(cal["az"] * tile_z + cal["bz"], townmap.SCALE * (7 * z - 35.5 - townmap.CROP[1]))

    def test_black_2s_map_is_its_two_layers_and_its_places_lines(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(relay, "OFFICIAL_DIR", Path(d)):
            path, other = Path(d) / "b2.nds", Path(d) / "pt.nds"
            path.write_bytes(black2_map())
            other.write_bytes(fake.platinum())
            data = townmap.render(path)
            self.assertEqual(struct.unpack(">II", data[16:24]), (256 * townmap.SCALE, 168 * townmap.SCALE))
            row, s = first_row(data), 3 * townmap.SCALE
            self.assertEqual([tuple(row[s * x:s * x + 3]) for x in range(3)], [RED, GREEN, (0, 0, 0)])
            # (pixel 0: below, its palette 1; pixel 1: above, its colour 0 see-through elsewhere; then nothing)
            lines = {"427": [4 * 10, 4 * 20, 4 * 10, 4 * 30], "5": [4 * 50, 4 * 60, 4 * 70, 4 * 60]}
            self.assertEqual(townmap.zones(path), lines)
            self.assertEqual(townmap.zones(other), {})  # (Platinum's map goes by its calibration alone)
            folder = Path(d) / "maps"
            self.assertEqual(relay.draw_town_maps(mock.Mock(roms={"IREO": path}), folder), ["IRE"])
            shown = relay.shown_maps(folder)["IRE"]
            self.assertEqual((shown["image"], shown["zones"], shown["ax"]), ("IRE.rom.png", lines, townmap.CALIBRATIONS["IRE"]["ax"]))

    def test_black_and_whites_map_is_black_2s_one_archive_on(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(relay, "OFFICIAL_DIR", Path(d)):
            black, wrong = Path(d) / "b.nds", Path(d) / "b-as-b2.nds"
            black.write_bytes(black2_map("IRBO", ("5", "6")))
            wrong.write_bytes(black2_map("IRBO"))  # (Black 2's archives: the picture would be the places)
            self.assertEqual(townmap.render(black)[:8], b"\x89PNG\r\n\x1a\n")
            lines = {"427": [4 * 10, 4 * 20, 4 * 10, 4 * 30], "5": [4 * 50, 4 * 60, 4 * 70, 4 * 60]}
            self.assertEqual(townmap.zones(black), lines)
            with self.assertRaises(townmap.terrain.RomError):
                townmap.render(wrong)
            folder = Path(d) / "maps"
            # (White, IRAO, is Black's pair: one map for both.)
            self.assertEqual(relay.draw_town_maps(mock.Mock(roms={"IRAO": black, "IRBO": black}), folder), ["IRB"])
            shown = relay.shown_maps(folder)["IRB"]
            self.assertEqual((shown["image"], shown["zones"]), ("IRB.rom.png", lines))

    def test_black_and_whites_zones_are_named_after_their_places(self):
        spec = importlib.util.spec_from_file_location("bw1_maps_table", ROOT / "tools/bw1/maps_table.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)

        def head(matrix, parent, place):
            fields = [0] * 22
            fields[tool.MATRIX], fields[tool.PARENT], fields[tool.PLACE] = matrix, parent, place | 3 << 10  # (the window's bits)
            return tool.HEADER.pack(*fields)
        # Black City and Route 1 outside (their own parents), a room of Black City, a gate of its own, a spot with
        # no parent (one past the zones), a nameless zone.
        zones = [head(0, 0, 50), head(0, 1, 14), head(5, 0, 50), head(7, 3, 106), head(0, 9999, 33), head(0, 5, 0)]
        subs = [fake.entry("a", 0xF001) + b"\0", fake.entry("0", 0xF002) + b"\0", fake.entry("1", 0xF003) + b"\0",
                fake.entry("2") + fake.entry("3") + b"\0"]
        with tempfile.TemporaryDirectory() as d:
            path, out = Path(d) / "b.nds", Path(d) / "bw1_maps.json"
            path.write_bytes(fake.nds("IRBO", subs, [0, 0, 0, 0], [fake.narc([b"".join(zones)]), fake.narc([])]))
            tool.main(path, out)
            t = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(t["names"], ["Black City", "Route 1", "Black City Inside", "Accumula Gate", "Pinwheel Forest", ""])
        self.assertEqual(t["kinds"], ["town", "route", "other", "other", "other", "other"])
        self.assertEqual(t["parent"], [None, None, 0, None, None, None])
        self.assertEqual(t["spots"], ["Pinwheel Forest"])
        self.assertEqual((t["french"]["Black City"], t["french"]["Route 17"]), ("Ville Noire", "Chenal 17"))

    def test_black_2s_places_fall_near_their_straight_fit(self):
        # Nimbasa City, 132, 91 on the game's map, is the middle of its four blocks, (12, 13) to (13, 14).
        cal = townmap.CALIBRATIONS["IRE"]
        self.assertAlmostEqual((cal["ax"] * 13 * 32 + cal["bx"]) / townmap.SCALE, 132, delta=4)
        self.assertAlmostEqual((cal["az"] * 14 * 32 + cal["bz"]) / townmap.SCALE, 91, delta=4)


class ChoiceTest(unittest.TestCase):
    def test_the_games_map_unless_the_organiser_chose_theirs(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(relay, "OFFICIAL_DIR", Path(d)):
            folder, api = Path(d), relay.RelayServer(relay.Hub()).api
            self.assertEqual(relay.shown_maps(folder), {})
            (folder / "CPU.rom.png").write_bytes(b"\x89PNG")
            shown = relay.shown_maps(folder)["CPU"]
            self.assertEqual((shown["image"], shown["rom"], shown["own"], shown["ax"]), ("CPU.rom.png", True, False, townmap.CALIBRATION["ax"]))
            self.assertEqual(api("/api/mapuse", {"game": "CPU", "use": "image"})[0], "400 Bad Request")  # none of theirs yet
            (folder / "calibration.json").write_text(json.dumps({"CPU": {"image": "CPU.png", "ax": 1, "bx": 0, "az": 1, "bz": 0}}))
            self.assertTrue(relay.shown_maps(folder)["CPU"]["own"])                # the game's still, theirs offered
            self.assertEqual(api("/api/mapuse", {"game": "CPU", "use": "image"})[0], "200 OK")
            self.assertEqual(relay.shown_maps(folder)["CPU"]["image"], "CPU.png")  # theirs, as they calibrated it
            self.assertTrue(relay.shown_maps(folder)["CPU"]["rom_ready"])
            api("/api/mapuse", {"game": "CPU", "use": "rom"})
            self.assertEqual(relay.shown_maps(folder)["CPU"]["image"], "CPU.rom.png")
            self.assertEqual(api("/api/mapuse", {"game": "CPU", "use": "both"})[0], "400 Bad Request")


if __name__ == "__main__":
    unittest.main()
