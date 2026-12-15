"""Tests for the Pokemon's icons on the race pages: python -m unittest discover pokerace"""
import struct
import unittest
import zlib

import icons
import terrain
import townmap


def ncgr(first_byte_of_tile_5: int) -> bytes:
    head = bytearray(0x30)
    struct.pack_into("<I", head, 0x1C, 3)              # 4-bit tiles
    struct.pack_into("<II", head, 0x28, 1024, 0x18)    # their size, and where they start (0x30)
    tiles = bytearray(1024)
    tiles[5 * 32] = first_byte_of_tile_5               # tile 5: the second row's second, (8, 8)
    return bytes(head + tiles)


def nclr(colours: dict) -> bytes:
    head = bytearray(0x28)
    struct.pack_into("<II", head, 0x20, 96, 0x10)      # 3 palettes of 16, starting at 0x28
    data = bytearray(96)
    for i, c in colours.items():
        struct.pack_into("<H", data, 2 * i, c)
    return bytes(head + data)


class IconsTest(unittest.TestCase):
    def test_an_icon_is_drawn_with_its_palette_and_a_see_through_background(self):
        colours = townmap.palette(nclr({17: 0x001F, 18: 0x7C00, 1: 0x03E0}))  # palette 1: red, blue
        picture = icons.icon(ncgr(0x21), colours, 1)
        self.assertEqual(picture[8][8], (255, 0, 0, 255))
        self.assertEqual(picture[8][9], (0, 0, 255, 255))
        self.assertEqual(picture[0][0], (0, 0, 0, 0))

    def test_the_palettes_are_found_by_their_first_species(self):
        gen5 = b"code" + icons.GEN5_TABLE + bytes([0x21])  # (the male's in the low half)
        self.assertEqual(icons.palettes(gen5, 13, True)[1:5], [1, 1, 1, 0])
        self.assertEqual(icons.palettes(gen5, 13, True)[12], 1)
        self.assertEqual(icons.palettes(b"x" + icons.GEN4_TABLE, 12, False)[8], 2)
        with self.assertRaises(terrain.RomError):
            icons.palettes(b"no table here", 12, False)

    def test_the_hacks_later_species_are_found_with_their_icon_and_palette(self):
        later = list(icons.HACK_FIRST) + [1007] + [0] * (icons.HACK_COUNT - len(icons.HACK_FIRST) - 1)
        main = b"xy" + struct.pack("<%dH" % icons.HACK_COUNT, *(n | (2 << 14 if n == 1007 else 0) for n in later))
        found = icons.hack_species(main)
        self.assertEqual(found[656], (icons.HACK_ICONS, 0))         # (the hack's 710th: the first after Black 2's)
        self.assertEqual(found[1007], (icons.HACK_ICONS + 12, 2))   # (its 716th, palette 2)
        with self.assertRaises(terrain.RomError):
            icons.hack_species(b"no table here" * 100)

    def test_a_picture_with_see_through_colours_is_an_rgba_png(self):
        data = townmap.png([[(1, 2, 3, 0), (4, 5, 6, 255)]], (0, 0, 2, 1), 1)
        self.assertEqual(data[25], 6)  # (IHDR's colour type)
        rows = zlib.decompress(data[data.index(b"IDAT") + 4:data.index(b"IEND") - 8])
        self.assertEqual(rows, b"\0" + bytes([1, 2, 3, 0, 4, 5, 6, 255]))
        self.assertEqual(townmap.png([[(1, 2, 3)]], (0, 0, 1, 1), 1)[25], 2)


if __name__ == "__main__":
    unittest.main()
