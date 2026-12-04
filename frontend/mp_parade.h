// PokeRace: the Pokemon invasion malus (pokerace/effects.py, "parade"): for a minute and a half of
// play, Pokemon taken at random from the player's own ROM cross the screen in front of the game,
// hopping and moving as their battle sprite does.
//
// The pictures are the game's battle sprites, read from the ROM when the malus comes (nothing of
// the game is in this project).
//  - The fourth generation's (Platinum's poketool/pokegra/pl_pokegra.narc, HeartGold and
//    SoulSilver's a/0/0/4; each game's table, mp_game.h): six files a species, the female's and the
//    male's back, the female's and the male's front, its palette and its shiny one. A front is 160
//    by 80 pixels, the two 80 by 80 poses of its animation side by side, 16 colours (a pixel a
//    nibble, the low one first), its 16-bit words XORed with a seed that starts as the first word
//    and goes on as seed * 0x4E6D + 0x6073 (the sprites' encryption in Platinum and HeartGold).
//  - The fifth generation's (a/0/0/4 in Black, White, Black 2 and White 2): twenty files a species,
//    most LZ11-compressed. A Pokemon is drawn in parts, as the game animates it: a sheet of body
//    parts (+2, 32 tiles wide), its cells (+4: each a few OAMs over the sheet), its sequences (+5:
//    for each part, which cell when and moved how far) and its multi-cells (+6: the parts of a pose
//    and where each goes; the first is the one a battle shows). Its palette is +18. The sequences'
//    turns and stretches are left out: only their moves are.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <vector>

#include "mp_sprites.h"
#include "ui.h"

class MpParade
{
public:
    static constexpr int Pool = 12;          // Pokemon read for one invasion
    static constexpr int OnScreen = 8;       // crossing at a time
    static constexpr float ScreenRows = 180; // the window's height in sprite pixels (a Pokemon: up to half)

    // A fresh set of Pokemon from the battle sprites' archive `archive` in the ROM at `romPath`
    // (`gen5`: the fifth generation's), already on their way across: false when none could be read.
    bool Load(const std::string& romPath, const char* archive, bool gen5)
    {
        Mons.clear();
        Walkers.clear();
        Archive a;
        const uint32_t per = gen5 ? Gen5Files : Gen4Files, species = gen5 ? Gen5Species : Gen4Species;
        if (!a.Open(romPath, archive) || a.files < (species + 1) * per) return false;
        std::vector<uint32_t> picked;
        for (int tries = 0; (int)Mons.size() < Pool && tries < Pool * 4; tries++)
        {
            const uint32_t s = 1 + Rng() % species;
            if (std::find(picked.begin(), picked.end(), s) != picked.end()) continue; // (each one once)
            picked.push_back(s);
            Mon mon;
            if (gen5 ? Gen5(a, s, mon) : Gen4(a, s, mon)) Mons.push_back(Cropped(mon));
        }
        for (int i = 0; i < OnScreen && !Mons.empty(); i++) Walkers.push_back(Next(true));
        return !Mons.empty();
    }

    // `ms` of play (Multiplayer::Tick): they go on across, and each one gone is followed by another.
    void Tick(int64_t ms)
    {
        Clock += ms;
        for (Walker& w : Walkers)
        {
            w.x += w.speed * ms / 1000.0f;
            if (w.x < -0.3f || w.x > 1.3f) w = Next(false);
        }
    }

    // On the overlay, over the game: true if anything was drawn.
    bool Draw(Canvas& c) const
    {
        const float texel = std::max(1.0f, c.h / ScreenRows);
        for (const Walker& w : Walkers)
        {
            const Mon& m = Mons[(size_t)w.mon];
            const int64_t t = Clock + w.phase;
            const float hop = std::abs(std::sin(t / 160.0f)) * 12 * texel;
            const uint32_t* px = m.px.data() + (size_t)(t / m.frameMs % m.frames) * m.w * m.h;
            // (They face the player and the left: turned round when they go right.)
            c.Image(w.x * c.w - m.w * texel / 2, w.y * c.h - m.h * texel / 2 - hop, texel, px, m.w, m.h, 0, w.speed > 0);
        }
        return !Walkers.empty();
    }

private:
    static constexpr uint32_t Gen4Files = 6, Gen4Species = 493;  // (Arceus the last)
    static constexpr uint32_t Gen5Files = 20, Gen5Species = 649; // (Genesect the last)
    static constexpr int Gen4Size = 80, Gen4PoseMs = 280;
    // A fifth-generation Pokemon is drawn round its feet into a frame this big (the largest reach
    // 77 to a side and 99 up), at this many times (DS frames) of its animation, shown that long.
    static constexpr int Gen5W = 160, Gen5H = 104, Gen5FeetX = 80, Gen5FeetY = 100;
    static constexpr int Gen5Frames = 16, Gen5Step = 6, Gen5FrameMs = 100;

    struct Mon
    {
        int w = 0, h = 0, frames = 0, frameMs = 1;
        std::vector<uint32_t> px; // its frames one after the other, w by h each (ARGB, 0 see-through), facing left
    };
    struct Walker
    {
        int mon;
        float x, y;    // its middle, in parts of the screen's width and height
        float speed;   // screens a second, to the right when positive
        int64_t phase; // its own hop and frame, so that they do not all move together
    };
    std::vector<Mon> Mons;
    std::vector<Walker> Walkers;
    int64_t Clock = 0;
    std::mt19937 Rng { std::random_device {}() };

    static uint32_t U32(const std::vector<uint8_t>& d, size_t o) { return MpSprites::U32(d, o); }
    static uint16_t U16(const std::vector<uint8_t>& d, size_t o) { return MpSprites::U16(d, o); }
    static int S16(const std::vector<uint8_t>& d, size_t o) { return (int16_t)U16(d, o); }

    // The archive in the ROM, its files read one at a time (and decompressed: LZ11).
    struct Archive
    {
        FILE* f = nullptr;
        std::vector<uint8_t> btaf; // its member table: where each file starts and ends
        uint32_t data = 0, files = 0;
        ~Archive()
        {
            if (f) fclose(f);
        }
        bool Open(const std::string& romPath, const char* path)
        {
            f = fopen(romPath.c_str(), "rb");
            std::vector<uint8_t> head, fnt, fat, btnf;
            if (!f || !MpSprites::Read(f, 0, 0x200, head) || !MpSprites::Read(f, U32(head, 0x40), U32(head, 0x44), fnt) ||
                !MpSprites::Read(f, U32(head, 0x48), U32(head, 0x4C), fat))
                return false;
            const int file = MpSprites::FindFile(fnt, 0xF000, path, 0);
            const uint32_t narc = file >= 0 ? U32(fat, (size_t)file * 8) : 0;
            // (Its member table, then its names' block, whose size says where the files begin.)
            if (file < 0 || !MpSprites::Read(f, narc + 0x10, 12, btaf) || memcmp(btaf.data(), "BTAF", 4) != 0) return false;
            const uint32_t size = U32(btaf, 4);
            if (size >= (1u << 20) || !MpSprites::Read(f, narc + 0x10, size, btaf) || !MpSprites::Read(f, narc + 0x10 + size, 8, btnf))
                return false;
            files = U32(btaf, 8);
            data = narc + 0x10 + size + U32(btnf, 4) + 8;
            return 12 + (size_t)files * 8 <= btaf.size();
        }
        bool Member(uint32_t m, std::vector<uint8_t>& out) const
        {
            const uint32_t start = U32(btaf, 12 + (size_t)m * 8), end = U32(btaf, 16 + (size_t)m * 8);
            if (m >= files || end <= start || end - start >= (1u << 18) || !MpSprites::Read(f, data + start, end - start, out)) return false;
            if (out[0] != 0x11) return true;
            std::vector<uint8_t> packed;
            packed.swap(out);
            return Unlz11(packed, out);
        }
    };

    // LZ11, the DS's LZ77 with longer copies: a flag byte, then for each of its bits (the top one
    // first) a byte as it is, or a copy of what came before (its length and distance in 2 to 4 bytes).
    static bool Unlz11(const std::vector<uint8_t>& in, std::vector<uint8_t>& out)
    {
        const size_t size = in.size() >= 4 ? (size_t)(in[1] | in[2] << 8 | in[3] << 16) : 0;
        if (!size || size >= (1u << 20)) return false;
        out.clear();
        out.reserve(size);
        size_t p = 4;
        while (out.size() < size)
        {
            if (p >= in.size()) return false;
            const uint8_t flags = in[p++];
            for (int bit = 0; bit < 8 && out.size() < size; bit++)
            {
                if (!(flags & (0x80 >> bit)))
                {
                    if (p >= in.size()) return false;
                    out.push_back(in[p++]);
                    continue;
                }
                const int kind = p < in.size() ? in[p] >> 4 : -1;
                const size_t need = kind == 0 ? 3 : kind == 1 ? 4 : 2;
                if (kind < 0 || p + need > in.size()) return false;
                size_t n, back;
                if (kind == 0)
                {
                    n = ((in[p] & 15) << 4 | in[p + 1] >> 4) + 0x11;
                    back = ((in[p + 1] & 15) << 8 | in[p + 2]) + 1;
                }
                else if (kind == 1)
                {
                    n = ((in[p] & 15) << 12 | in[p + 1] << 4 | in[p + 2] >> 4) + 0x111;
                    back = ((in[p + 2] & 15) << 8 | in[p + 3]) + 1;
                }
                else
                {
                    n = (size_t)kind + 1;
                    back = ((in[p] & 15) << 8 | in[p + 1]) + 1;
                }
                p += need;
                if (back > out.size()) return false;
                for (size_t k = 0; k < n && out.size() < size; k++) out.push_back(out[out.size() - back]);
            }
        }
        return true;
    }

    // A palette (NCLR)'s 16 colours, colour 0 see-through.
    static bool Palette(const std::vector<uint8_t>& pal, uint32_t argb[16])
    {
        const size_t at = U32(pal, 0x24) + 0x18;
        if (pal.size() < at + 32) return false;
        for (int i = 0; i < 16; i++)
        {
            const uint32_t c = U16(pal, at + i * 2);
            const uint32_t r = (c & 31) * 255 / 31, g = ((c >> 5) & 31) * 255 / 31, b = ((c >> 10) & 31) * 255 / 31;
            argb[i] = i == 0 ? 0 : 0xFF000000 | r << 16 | g << 8 | b;
        }
        return true;
    }

    // A fourth-generation Pokemon: its two poses (the male's front, or the female's for a species
    // of females only).
    static bool Gen4(const Archive& a, uint32_t s, Mon& mon)
    {
        std::vector<uint8_t> pal, pic;
        uint32_t argb[16];
        if (!a.Member(s * Gen4Files + 4, pal) || !Palette(pal, argb)) return false;
        auto front = [&](uint32_t file) {
            if (!a.Member(s * Gen4Files + file, pic) || pic.size() < 0x30) return false;
            const int w = U16(pic, 0x1A) * 8, h = U16(pic, 0x18) * 8;
            const size_t bytes = U32(pic, 0x28), at = U32(pic, 0x2C) + 0x18;
            return w == 2 * Gen4Size && h == Gen4Size && bytes == (size_t)w * h / 2 && at + bytes <= pic.size();
        };
        if (!front(3) && !front(2)) return false;
        std::vector<uint8_t> px(pic.begin() + U32(pic, 0x2C) + 0x18, pic.begin() + U32(pic, 0x2C) + 0x18 + U32(pic, 0x28));
        uint32_t seed = U16(px, 0);
        for (size_t i = 0; i + 1 < px.size(); i += 2)
        {
            const uint16_t word = (uint16_t)((px[i] | px[i + 1] << 8) ^ seed);
            px[i] = (uint8_t)word;
            px[i + 1] = (uint8_t)(word >> 8);
            seed = seed * 0x4E6D + 0x6073;
        }
        mon = { Gen4Size, Gen4Size, 2, Gen4PoseMs, std::vector<uint32_t>((size_t)2 * Gen4Size * Gen4Size) };
        for (int y = 0; y < Gen4Size; y++)
            for (int x = 0; x < 2 * Gen4Size; x++)
            {
                const int i = y * 2 * Gen4Size + x;
                mon.px[((size_t)(x / Gen4Size) * Gen4Size + y) * Gen4Size + x % Gen4Size] = argb[(px[i / 2] >> ((i & 1) * 4)) & 15];
            }
        return true;
    }

    // A fifth-generation Pokemon: its first multi-cell, each of its parts as its sequence has it at
    // each of Gen5Frames times.
    static bool Gen5(const Archive& a, uint32_t s, Mon& mon)
    {
        std::vector<uint8_t> sheet, cer, anr, mcr, pal;
        uint32_t argb[16];
        const uint32_t m = s * Gen5Files;
        if (!a.Member(m + 2, sheet) || !a.Member(m + 4, cer) || !a.Member(m + 5, anr) || !a.Member(m + 6, mcr) ||
            !a.Member(m + 18, pal) || !Palette(pal, argb) || sheet.size() < 0x30 || memcmp(cer.data(), "RECN", 4) != 0 ||
            memcmp(anr.data(), "RNAN", 4) != 0 || memcmp(mcr.data(), "RCMN", 4) != 0)
            return false;
        const size_t pixels = U32(sheet, 0x2C) + 0x18, sheetW = (size_t)U16(sheet, 0x1A) * 8;
        // (Cells: 8 bytes each, their OAMs after them; sequences: 16 bytes each, their frames' times
        // and data apart; the first multi-cell's nodes: 8 bytes each.)
        const size_t cells = 0x18 + U32(cer, 0x1C), oams = cells + (size_t)U16(cer, 0x18) * 8;
        const size_t seqs = 0x18 + U32(anr, 0x1C), frames = 0x18 + U32(anr, 0x20), data = 0x18 + U32(anr, 0x24);
        const size_t multi = 0x18 + U32(mcr, 0x1C), nodes = 0x18 + U32(mcr, 0x20) + U32(mcr, multi + 4);
        const int nodeCount = U16(mcr, multi), cellCount = U16(cer, 0x18), seqCount = U16(anr, 0x18);
        if (!nodeCount || !cellCount) return false;
        mon = { Gen5W, Gen5H, Gen5Frames, Gen5FrameMs, std::vector<uint32_t>((size_t)Gen5Frames * Gen5W * Gen5H) };
        static const uint8_t dims[3][4][2] = { { { 8, 8 }, { 16, 16 }, { 32, 32 }, { 64, 64 } },
                                               { { 16, 8 }, { 32, 8 }, { 32, 16 }, { 64, 32 } },
                                               { { 8, 16 }, { 8, 32 }, { 16, 32 }, { 32, 64 } } };
        for (int f = 0; f < Gen5Frames; f++)
        {
            uint32_t* out = mon.px.data() + (size_t)f * Gen5W * Gen5H;
            // (The first node and the first OAM of a cell in front: drawn last.)
            for (int n = nodeCount - 1; n >= 0; n--)
            {
                const size_t node = nodes + (size_t)n * 8;
                int cell, dx, dy;
                if (U16(mcr, node) >= seqCount || !Pose(anr, seqs, frames, data, U16(mcr, node), f * Gen5Step, cell, dx, dy) ||
                    cell >= cellCount)
                    continue;
                dx += S16(mcr, node + 2) + Gen5FeetX;
                dy += S16(mcr, node + 4) + Gen5FeetY;
                const size_t first = oams + U32(cer, cells + (size_t)cell * 8 + 4);
                for (int o = U16(cer, cells + (size_t)cell * 8) - 1; o >= 0; o--)
                {
                    const uint16_t a0 = U16(cer, first + o * 6), a1 = U16(cer, first + o * 6 + 2), a2 = U16(cer, first + o * 6 + 4);
                    if ((a0 >> 14) == 3) continue;
                    const int w = dims[a0 >> 14][a1 >> 14][0], h = dims[a0 >> 14][a1 >> 14][1];
                    const bool affine = a0 & 0x100, hf = !affine && (a1 & 0x1000), vf = !affine && (a1 & 0x2000);
                    // (An affine part of double size is drawn in the middle of twice its box.)
                    const int x = ((a1 & 0x1FF) ^ 0x100) - 0x100 + (affine && (a0 & 0x200) ? w / 2 : 0);
                    const int y = (int8_t)(a0 & 0xFF) + (affine && (a0 & 0x200) ? h / 2 : 0);
                    const size_t col = (size_t)(a2 & 0x3FF) % 32 * 8, row = (size_t)(a2 & 0x3FF) / 32 * 8; // (32 tiles a row)
                    for (int py = 0; py < h; py++)
                        for (int px = 0; px < w; px++)
                        {
                            const int X = dx + x + px, Y = dy + y + py;
                            const size_t sx = col + (hf ? w - 1 - px : px), sy = row + (vf ? h - 1 - py : py), i = sy * sheetW + sx;
                            if (X < 0 || X >= Gen5W || Y < 0 || Y >= Gen5H || sx >= sheetW || pixels + i / 2 >= sheet.size()) continue;
                            const uint32_t c = argb[(sheet[pixels + i / 2] >> ((i & 1) * 4)) & 15];
                            if (c) out[(size_t)Y * Gen5W + X] = c;
                        }
                }
            }
        }
        return true;
    }

    // Sequence `seq` at time `t` (DS frames, round and round): the cell it shows and how far it
    // moves it (the sequence's frames: its cell only, or with a turn, a stretch and a move, or a move).
    static bool Pose(const std::vector<uint8_t>& anr, size_t seqs, size_t frames, size_t data, uint32_t seq, int t, int& cell, int& dx,
                     int& dy)
    {
        const size_t e = seqs + (size_t)seq * 16, first = frames + U32(anr, e + 12);
        const uint32_t count = U16(anr, e), type = U16(anr, e + 4);
        int total = 0;
        for (uint32_t k = 0; k < count; k++) total += U16(anr, first + k * 8 + 4);
        if (!count || total <= 0) return false;
        t %= total;
        uint32_t k = 0;
        for (; k + 1 < count && t >= U16(anr, first + k * 8 + 4); k++) t -= U16(anr, first + k * 8 + 4);
        const size_t d = data + U32(anr, first + k * 8);
        cell = U16(anr, d);
        dx = type == 1 ? S16(anr, d + 12) : type == 2 ? S16(anr, d + 4) : 0;
        dy = type == 1 ? S16(anr, d + 14) : type == 2 ? S16(anr, d + 6) : 0;
        return true;
    }

    // Only the part of its frames it is seen in (so that it is drawn quickly), its middle kept.
    static Mon Cropped(const Mon& m)
    {
        int x0 = m.w, y0 = m.h, x1 = 0, y1 = 0;
        for (int f = 0; f < m.frames; f++)
            for (int y = 0; y < m.h; y++)
                for (int x = 0; x < m.w; x++)
                    if (m.px[((size_t)f * m.h + y) * m.w + x])
                    {
                        x0 = std::min(x0, x);
                        y0 = std::min(y0, y);
                        x1 = std::max(x1, x + 1);
                        y1 = std::max(y1, y + 1);
                    }
        if (x1 <= x0 || y1 <= y0) return m;
        Mon out = { x1 - x0, y1 - y0, m.frames, m.frameMs, {} };
        out.px.resize((size_t)m.frames * out.w * out.h);
        for (int f = 0; f < m.frames; f++)
            for (int y = 0; y < out.h; y++)
                std::copy_n(m.px.begin() + ((size_t)f * m.h + y0 + y) * m.w + x0, out.w, out.px.begin() + ((size_t)f * out.h + y) * out.w);
        return out;
    }

    // One more on its way, from either side at any height; `anywhere` (the first ones): already
    // somewhere across.
    Walker Next(bool anywhere)
    {
        auto between = [&](float lo, float hi) { return lo + (hi - lo) * (float)(Rng() % 1000) / 1000.0f; };
        Walker w;
        w.mon = (int)(Rng() % Mons.size());
        w.speed = between(0.08f, 0.2f) * (Rng() % 2 ? 1 : -1);
        w.x = anywhere ? between(-0.1f, 1.1f) : w.speed > 0 ? -0.25f : 1.25f;
        w.y = between(0.2f, 0.85f);
        w.phase = Rng() % 1000;
        return w;
    }
};
