"""The walking Pokemon of a Black 2 or White 2 made with omgkai's "Following Black & White 2" patch
(v1.0.0), kept in a small file of their own for PokeRace (frontend/mp_sprites.h, LoadFollowerPack):
one followers.bin in roms/followers/ serves every race ROM, Black 2's and White 2's, where the
patched ROM itself weighs 512 MB.

    python tools/bw2/follower_pack.py "Following Black 2.nds" roms/followers/followers.bin

What it reads, as the game does from the patched ROM (LoadPatchFollowersBeside): the model table
(a/0/4/7: 28 bytes a code, its id first, its texture file 16 bytes in), the patch's species table in
its overlay ((species, form << 8 | gender, id) from Bulbasaur's (1, 2, 0x1000) on), and the texture
files of the trainers' archive (a/0/4/8) the table names. It holds the game's sprites: for the
race's players only, never committed (like the ROMs).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

MAGIC = b"PRFOLLW1"
VANILLA_CODES = 1008  # the model table's codes in the games as sold
BULBASAUR = struct.pack("<6H", 1, 2, 0x1000, 2, 2, 0x1001)


def u16(d: bytes, o: int) -> int:
    return struct.unpack_from("<H", d, o)[0]


def u32(d: bytes, o: int) -> int:
    return struct.unpack_from("<I", d, o)[0]


class Rom:
    """A DS ROM's files by path, and its overlays (ARM9's)."""

    def __init__(self, path: Path):
        self.data = path.read_bytes()
        d = self.data
        self.fnt = d[u32(d, 0x40):u32(d, 0x40) + u32(d, 0x44)]
        self.fat = d[u32(d, 0x48):u32(d, 0x48) + u32(d, 0x4C)]
        self.ovt = d[u32(d, 0x50):u32(d, 0x50) + u32(d, 0x54)]

    def code(self) -> str:
        return self.data[0x0C:0x10].decode("latin1")

    def file_id(self, path: str, directory: int = 0xF000) -> int:
        part, _, rest = path.partition("/")
        p, fid = u32(self.fnt, (directory & 0xFFF) * 8), u16(self.fnt, (directory & 0xFFF) * 8 + 4)
        while self.fnt[p]:
            kind = self.fnt[p]
            name = self.fnt[p + 1:p + 1 + (kind & 0x7F)].decode("latin1")
            p += 1 + (kind & 0x7F)
            if kind & 0x80:
                sub = u16(self.fnt, p)
                p += 2
                if name == part and rest:
                    return self.file_id(rest, sub)
            else:
                if name == part and not rest:
                    return fid
                fid += 1
        raise KeyError(path)

    def file(self, fid: int) -> bytes:
        return self.data[u32(self.fat, fid * 8):u32(self.fat, fid * 8 + 4)]

    def overlays(self):
        """Each overlay as loaded, the last ones first (the patch's own is last)."""
        for n in reversed(range(len(self.ovt) // 32)):
            fid, flags = u32(self.ovt, n * 32 + 24), u32(self.ovt, n * 32 + 28)
            d = self.file(fid)
            yield unpack(d) if flags >> 24 & 1 else d


def narc(d: bytes) -> list[bytes]:
    btaf = u16(d, 12)
    count = u16(d, btaf + 8)
    btnf = btaf + u32(d, btaf + 4)
    gmif = btnf + u32(d, btnf + 4) + 8
    return [d[gmif + u32(d, btaf + 12 + m * 8):gmif + u32(d, btaf + 16 + m * 8)] for m in range(count)]


def unpack(d: bytes) -> bytes:
    """An overlay packed from its end backwards (as the C++ Unpack)."""
    footer, grows = u32(d, len(d) - 8), u32(d, len(d) - 4)
    packed, own = footer & 0xFFFFFF, footer >> 24
    out = bytearray(d) + bytearray(grows)
    src, dst, limit = len(d) - own, len(out), len(d) - packed
    while src > limit:
        src -= 1
        flags = out[src]
        for _ in range(8):
            if src <= limit:
                break
            if flags & 0x80:
                src -= 2
                v = out[src] | out[src + 1] << 8
                for _ in range((v >> 12) + 3):
                    dst -= 1
                    out[dst] = out[dst + (v & 0xFFF) + 3]
            else:
                src -= 1
                dst -= 1
                out[dst] = out[src]
            flags = (flags << 1) & 0xFF
    return bytes(out)


def species_table(rom: Rom, files: dict[int, int]) -> list[tuple[int, int, int]]:
    """(species, form << 8 | gender, texture file) for each entry of the patch's table."""
    for d in rom.overlays():
        at = d.find(BULBASAUR)
        if at < 0:
            continue
        out, ident = [], 0x1000
        while at + 6 <= len(d):
            species, kind, i = struct.unpack_from("<3H", d, at)
            if not 1 <= species <= 700 or kind & 0xFF > 2 or i != ident or i not in files:
                break
            out.append((species, kind, files[i]))
            at, ident = at + 6, ident + 1
        return out
    return []


def pack(rom_path: Path) -> bytes:
    rom = Rom(rom_path)
    if rom.code()[:3] not in ("IRE", "IRD"):
        raise SystemExit(f"{rom_path}: not a Black 2 or White 2 ({rom.code()})")
    table = narc(rom.file(rom.file_id("a/0/4/7")))[0]
    if u32(table, 0) <= VANILLA_CODES:
        raise SystemExit(f"{rom_path}: no walking Pokemon (not made with the Following patch)")
    files = {u16(table, at): u16(table, at + 16) for at in range(4, len(table) - 27, 28)}
    mons = species_table(rom, files)
    if len(mons) < 649:
        raise SystemExit(f"{rom_path}: the patch's species table not found ({len(mons)} entries)")
    textures = narc(rom.file(rom.file_id("a/0/4/8")))
    used = sorted({f for _, _, f in mons})
    out = bytearray(MAGIC + struct.pack("<I", len(mons)))
    for species, kind, f in mons:
        out += struct.pack("<4H", species, kind, f, 0)
    out += struct.pack("<I", len(used))
    for f in used:
        out += struct.pack("<HHI", f, 0, len(textures[f])) + textures[f]
    return bytes(out)


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    data = pack(Path(sys.argv[1]))
    out = Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"{out}: {len(data) // 1024} KB")


if __name__ == "__main__":
    main()
