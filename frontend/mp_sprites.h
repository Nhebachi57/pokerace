// PokeRace: the trainers' own overworld sprites, so that the other players look like the player
// does. They are read from the player's ROM when the game starts (nothing of the game is in this
// project). Platinum keeps each character's frames in data/mmodel/mmodel.narc, one texture file
// (NSBTX) a character: 32 frames of 32 by 32 texels in 16 colours, "<name>.1" to ".32", four a
// direction (up, down, left, right: standing, a step, standing, the other step), walking then
// running. Lucas is pl_boy01c and Dawn pl_girl01c (their Platinum clothes; "hero" and "heroine"
// are Diamond and Pearl's). HeartGold and SoulSilver keep theirs the same way in a/0/8/1, Ethan
// "hero" and Lyra "heroine". Each game's archive and names are in its table (mp_game.h); found by
// their names, so a ROM in another language does too. Black 2 and White 2 keep Nate and Rosa the
// same way in a/0/4/8, Black and White Hilbert and Hilda in a/0/4/9, found by their object codes
// instead (LoadGen5).
#pragma once
#include <algorithm>
#include "basegame.h"
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <map>
#include <string>
#include <vector>

class MpSprites
{
    friend class MpParade; // (the Pokemon invasion reads the ROM the same way: mp_parade.h)

public:
    static constexpr int Size = 32, Frames = 32;

    // Reads them from the ROM at `romPath`: the archive at `archive`, the boy's and the girl's
    // frames by their names; false when it cannot (the coloured figures stay).
    bool Load(const std::string& romPath, const char* archive, const char* boy, const char* girl,
              const char* const (*rides)[2] = nullptr)
    {
        std::vector<uint8_t> narc;
        if (!RomFile(romPath, archive, narc)) return false;
        const char* names[2] = { boy, girl };
        for (int g = 0; g < 2; g++)
            if (!FromNarc(narc, names[g], Texels[g])) return false;
        // On a bike and surfing (`rides`, by name too): the bike's first 16 frames are the walking
        // ones' order, surfing has one a direction. One that cannot be read leaves the walking frames.
        for (int r = 0; rides && r < Rides; r++)
            for (int g = 0; g < 2; g++)
            {
                std::vector<uint32_t> frames;
                if (rides[r][g] && FromNarc(narc, rides[r][g], frames, 4 * Gen4PerDir[r]))
                    RideTexels[r][g] = Fours(frames, Gen4PerDir[r]);
            }
        return true;
    }

    // The fifth generation's: the same 32 by 32 textures, in `models` (Black 2's a/0/4/8, Black's
    // a/0/4/9), but not named after their character: each one's file is its object code's first
    // resource in the model table (`table`'s first file: 28 bytes a code from 4 bytes in, the
    // resource 16 bytes into it, field_actor.h's FieldActorConfig). Black's Hilbert and Hilda, like
    // Black 2's Nate and Rosa, have three a direction (standing, a step, the other step), walking
    // then running, from ".1" in Black (32 textures, the last 8 empty: not Platinum's four a
    // direction, which made them turn at every step) and ".0" in Black 2, made into the four above.
    bool LoadGen5(const std::string& romPath, const char* tableArchive, const char* models, uint16_t boyCode, uint16_t girlCode)
    {
        std::vector<uint8_t> tableNarc, table, narc, t;
        std::vector<Entry> textures;
        std::string base;
        if (!RomFile(romPath, tableArchive, tableNarc) || !NarcMember(tableNarc, 0, table) || !RomFile(romPath, models, narc))
            return false;
        const uint16_t codes[2] = { boyCode, girlCode };
        for (int g = 0; g < 2; g++)
        {
            if (!Gen5Model(table, narc, codes[g], t, textures, base)) return false;
            std::vector<uint32_t> three;
            if (!Decode(t, textures, base, three, Gen5Frames, FromZero(textures, base) ? 0 : 1)) return false;
            static const int steps[4] = { 0, 1, 0, 2 };
            Texels[g].resize((size_t)Frames * Size * Size);
            for (int f = 0; f < Frames; f++)
            {
                const int from = f / 16 * 12 + f / 4 % 4 * 3 + steps[f % 4];
                std::copy_n(three.begin() + (size_t)from * Size * Size, Size * Size, Texels[g].begin() + (size_t)f * Size * Size);
            }
        }
        // On a bike and surfing: the next two codes (field_player.c's PLAYER_SPRITE_MAP), three
        // frames a direction on the bike and one surfing, from ".1" in Black and ".0" in Black 2.
        for (int r = 0; r < Rides; r++)
            for (int g = 0; g < 2; g++)
            {
                std::vector<uint32_t> frames;
                if (!Gen5Model(table, narc, (uint16_t)(codes[g] + 1 + r), t, textures, base)) continue;
                if (Decode(t, textures, base, frames, 4 * Gen5PerDir[r], FromZero(textures, base) ? 0 : 1))
                    RideTexels[r][g] = Fours(frames, Gen5PerDir[r]);
            }
        return true;
    }

    // HeartGold and SoulSilver's walking Pokemon, in the trainers' archive (a/0/8/1): one texture
    // file a species from member 297 on, one more for each of its forms or for its females, in the
    // games' own order (arm9 0x02069D70 and its tables). 8 frames of 32 by 32 texels (64 by 64 for
    // the largest), two a direction (up, down, left, right); the shiny colours its second palette.
    bool LoadFollowers(const std::string& romPath, const char* archive) { return RomFile(romPath, archive, FollowNarc); }

    // Black 2 and White 2 have no walking Pokemon of their own: HeartGold's or SoulSilver's, from
    // that ROM beside `romPath` (RomsBeside: the race's download keeps all seven in roms/), species
    // 1 to 493. Found by its game code (any language); false when there is none.
    bool LoadFollowersBeside(const std::string& romPath)
    {
        for (const std::string& path : RomsBeside(romPath))
        {
            const std::string code = GameCode(path);
            if ((code.compare(0, 3, "IPK") == 0 || code.compare(0, 3, "IPG") == 0) && LoadFollowers(path, "a/0/8/1")) return true;
        }
        return false;
    }

    // And all 649 species, Unova's too, from a Black 2 or White 2 made with omgkai's patch
    // "Following Black & White 2" (v1.0.0) beside it: only read for its sprites, never played (the
    // race keeps its own ROM). The patch adds them to the trainers' archive (a/0/4/8), each with a
    // code in the model table (a/0/4/7: 28 bytes a code, its id first, its texture file 16 bytes
    // in), and keeps its species table in an overlay of its own: (species, form << 8 | gender, id)
    // from Bulbasaur's (1, 2, 0x1000) on, gender 0 male, 1 female, 2 either. False when there is none.
    // Or the same, kept in a small file of their own (followers.bin, tools/bw2/follower_pack.py),
    // so that one file in the friends' download serves every race ROM, Black 2's and White 2's.
    bool LoadPatchFollowersBeside(const std::string& romPath)
    {
        for (const std::string& path : RomsBeside(romPath, "followers.bin"))
            if (LoadFollowerPack(path)) return true;
        for (const std::string& path : RomsBeside(romPath))
        {
            const std::string code = GameCode(path);
            std::vector<uint8_t> tableNarc, table, narc;
            if ((code.compare(0, 3, "IRE") != 0 && code.compare(0, 3, "IRD") != 0) || !RomFile(path, "a/0/4/7", tableNarc) ||
                !NarcMember(tableNarc, 0, table) || U32(table, 0) <= VanillaCodes)
                continue;
            std::map<uint16_t, uint16_t> files; // each code's id: its texture file
            for (size_t at = 4; at + Gen5ConfigSize <= table.size(); at += Gen5ConfigSize)
                files[U16(table, at)] = U16(table, at + Gen5ConfigRes);
            std::vector<PatchMon> mons;
            if (!PatchTable(path, files, mons) || !RomFile(path, "a/0/4/8", narc)) continue;
            PatchFiles.clear();
            for (const PatchMon& m : mons)
                if (!PatchFiles.count(m.file) && !NarcMember(narc, m.file, PatchFiles[m.file])) PatchFiles.erase(m.file);
            PatchMons = std::move(mons);
            return true;
        }
        return false;
    }
    // followers.bin: "PRFOLLW1", the species table (a count, then species, form << 8 | gender,
    // texture file, 0: 16 bits each), the texture files (a count, then each one's number, 0, its
    // size in 32 bits and its bytes). False when it is not one.
    bool LoadFollowerPack(const std::string& path)
    {
        std::vector<uint8_t> d;
        FILE* f = fopen(path.c_str(), "rb");
        if (!f) return false;
        const bool read = fseek(f, 0, SEEK_END) == 0 && ftell(f) > 16 && ftell(f) < (32l << 20) && Read(f, 0, (uint32_t)ftell(f), d);
        fclose(f);
        if (!read || memcmp(d.data(), "PRFOLLW1", 8) != 0) return false;
        std::vector<PatchMon> mons;
        size_t at = 12;
        for (uint32_t n = U32(d, 8); n-- > 0 && at + 8 <= d.size(); at += 8)
            mons.push_back({ U16(d, at), U16(d, at + 2), U16(d, at + 4) });
        std::map<uint16_t, std::vector<uint8_t>> files;
        const uint32_t count = U32(d, at);
        for (at += 4; files.size() < count && at + 8 <= d.size();)
        {
            const uint32_t size = U32(d, at + 4);
            if (size > d.size() - at - 8) return false;
            files[U16(d, at)].assign(d.begin() + at + 8, d.begin() + at + 8 + size);
            at += 8 + size;
        }
        if (mons.size() < 649 || files.size() != count) return false;
        PatchMons = std::move(mons);
        PatchFiles = std::move(files);
        return true;
    }

    // Boundless Black 2 (IMWE) walks its own Pokemon behind the player, every species to the ninth
    // generation and many forms, in the trainers' archive (a/0/4/8) from file 975 on: two files a
    // sprite, its colours then its shiny ones. Which sprite a species (the hack's numbers) and form
    // has, its arm9 works out (0x020AEEC4 in v1.0.8) from three tables it copies to 0x0220EA3C on:
    // the species that have one (a bit each, 32 a word), the sprites before each word's species,
    // and the 201 forms that have their own (species << 5 | form, sorted). Found by its first forms,
    // Alolan Rattata's and Raticate's, and checked against each other. False when there are none.
    bool LoadHackFollowers(const std::string& romPath)
    {
        std::vector<uint8_t> head, arm9;
        FILE* f = fopen(romPath.c_str(), "rb");
        if (!f) return false;
        const bool read = Read(f, 0, 0x200, head) && U32(head, 0x2C) < (4u << 20) && Read(f, U32(head, 0x20), U32(head, 0x2C), arm9);
        fclose(f);
        if (!read) return false;
        std::vector<uint8_t> unpacked = Unpack(arm9);
        if (!unpacked.empty()) arm9 = std::move(unpacked); // (a randomizer may have written it unpacked: the race's ROMs)
        static const uint8_t rattata[] = { 0x61, 0x02, 0x81, 0x02 }; // (19 << 5 | 1, 20 << 5 | 1)
        const size_t forms = (size_t)(std::search(arm9.begin(), arm9.end(), std::begin(rattata), std::end(rattata)) - arm9.begin());
        const size_t bits = forms + HackForms * 2, before = forms - 0x522 + 0x0C;
        if (forms < 0x522 || bits + HackWords * 4 > arm9.size()) return false;
        for (int i = 0; i < HackForms; i++)
            HackFormKeys[i] = U16(arm9, forms + i * 2);
        for (int i = 0; i < HackWords; i++)
        {
            HackBits[i] = U32(arm9, bits + i * 4);
            HackBefore[i] = U16(arm9, before + i * 2);
            if (i ? HackBefore[i] != HackBefore[i - 1] + Popcount(HackBits[i - 1]) : HackBefore[0] != 0) return false;
        }
        return std::is_sorted(std::begin(HackFormKeys), std::end(HackFormKeys)) && RomFile(romPath, "a/0/4/8", HackNarc);
    }

    // The files called `name` (ending so: ".nds" for the ROMs) in `romPath`'s folder and in its
    // "followers" folder (out of the game list's sight: launcher.h reads roms/ alone). (File names
    // are UTF-8 in the C library: CMakeLists.txt.)
    static std::vector<std::string> RomsBeside(const std::string& romPath, const std::string& name = ".nds")
    {
        std::vector<std::string> out;
        std::filesystem::path dir = std::filesystem::u8path(romPath).parent_path();
        if (dir.empty()) dir = ".";
        for (const std::filesystem::path& d : { dir, dir / "followers" })
        {
            std::error_code err;
            for (std::filesystem::directory_iterator it(d, err), end; !err && it != end; it.increment(err))
            {
                std::string path = it->path().u8string(), lower = path;
                std::transform(lower.begin(), lower.end(), lower.begin(), [](unsigned char c) { return (char)tolower(c); });
                if (lower.size() >= name.size() && lower.compare(lower.size() - name.size(), name.size(), name) == 0)
                    out.push_back(path);
            }
        }
        return out;
    }
    // A ROM's four-letter game code (IREO: Black 2), or "".
    static std::string GameCode(const std::string& path)
    {
        FILE* f = fopen(path.c_str(), "rb");
        if (!f) return "";
        char code[4] = {};
        const bool ok = fseek(f, 0x0C, SEEK_SET) == 0 && fread(code, 1, 4, f) == 4;
        fclose(f);
        return ok ? BaseGameCode(std::string(code, 4)) : "";
    }

    // The walking Pokemon `lead` (MpState::lead: its species, bit 11 shiny, 12 female, 13 on its
    // form), its frame (the direction x 2 + its step): `size` texels a side; nullptr if there is none.
    const uint32_t* Follower(int lead, int frame, int& size)
    {
        auto found = Followers.find(lead);
        if (found == Followers.end())
        {
            std::vector<uint8_t> file, t;
            Follow f;
            const int species = lead & 0x7FF, form = lead >> 13 & 31;
            const bool female = lead >> 12 & 1;
            // (HeartGold's first, with their shiny colours; the patch's for Unova's, or all without it.)
            const int member = FollowNarc.empty() ? -1 : FollowerMember(species, form, female);
            const PatchMon* mon = PatchFor(species, form, female);
            const int hack = HackNarc.empty() ? -1 : HackFollower(HackSpecies(species), form);
            if (!(hack >= 0 && NarcMember(HackNarc, (size_t)(HackFirstFile + hack * 2 + (lead >> 11 & 1)), file) &&
                  Tex0(file, 0, file.size(), t) && DecodePatchFollower(t, f)) &&
                !(member >= 0 && NarcMember(FollowNarc, (size_t)member, file) && Tex0(file, 0, file.size(), t) &&
                  DecodeFollower(t, lead >> 11 & 1, f)) &&
                !(mon && PatchFiles.count(mon->file) && Tex0(PatchFiles[mon->file], 0, PatchFiles[mon->file].size(), t) &&
                  DecodePatchFollower(t, f)))
                f = Follow();
            found = Followers.emplace(lead, std::move(f)).first;
        }
        const Follow& f = found->second;
        if (f.texels.empty() || frame < 0 || frame >= FollowFrames) return nullptr;
        size = f.size;
        return f.texels.data() + (size_t)frame * f.size * f.size;
    }

    // A frame's texels (ARGB, alpha 0 where transparent), or nullptr: gender 0 Lucas, 1 Dawn;
    // `ride` the game's player state (1 on a bike, 2 surfing: their frames when the ROM had them).
    const uint32_t* Frame(int gender, int frame, int ride = 0) const
    {
        if (ride >= 1 && ride <= Rides && frame >= 0 && frame < RideFrames)
        {
            const std::vector<uint32_t>& r = RideTexels[ride - 1][gender & 1];
            if (!r.empty()) return r.data() + (size_t)frame * Size * Size;
        }
        const std::vector<uint32_t>& t = Texels[gender & 1];
        if (t.empty() || frame < 0 || frame >= Frames) return nullptr;
        return t.data() + (size_t)frame * Size * Size;
    }

    // The ROM's file `path` (under 32 MB), read whole into `out`; false when it cannot be.
    static bool RomFile(const std::string& romPath, const char* path, std::vector<uint8_t>& out)
    {
        FILE* f = fopen(romPath.c_str(), "rb");
        if (!f) return false;
        std::vector<uint8_t> head, fnt, fat;
        uint32_t start = 0, end = 0;
        bool ok = Read(f, 0, 0x200, head);
        if (ok)
        {
            ok = Read(f, U32(head, 0x40), U32(head, 0x44), fnt) && Read(f, U32(head, 0x48), U32(head, 0x4C), fat);
            const int file = ok ? FindFile(fnt, 0xF000, path, 0) : -1;
            ok = file >= 0 && (size_t)file * 8 + 8 <= fat.size();
            if (ok)
            {
                start = U32(fat, (size_t)file * 8);
                end = U32(fat, (size_t)file * 8 + 4);
            }
        }
        ok = ok && end > start && end - start < (32u << 20) && Read(f, start, end - start, out);
        fclose(f);
        return ok;
    }
    // A NARC archive's member `m` (BTAF: each member's start and end in the GMIF's data), or false.
    static bool NarcMember(const std::vector<uint8_t>& narc, size_t m, std::vector<uint8_t>& out)
    {
        if (narc.size() < 16 || memcmp(narc.data(), "NARC", 4) != 0) return false;
        const size_t btaf = U16(narc, 12), count = U16(narc, btaf + 8);
        const size_t btnf = btaf + U32(narc, btaf + 4), gmif = btnf + U32(narc, btnf + 4) + 8;
        if (m >= count || btaf + 12 + count * 8 > narc.size() || memcmp(&narc[btaf], "BTAF", 4) != 0) return false;
        const size_t start = gmif + U32(narc, btaf + 12 + m * 8), end = gmif + U32(narc, btaf + 16 + m * 8);
        if (end > narc.size() || end < start) return false;
        out.assign(narc.begin() + start, narc.begin() + end);
        return true;
    }

private:
    static constexpr int Rides = 2, RideFrames = 16;
    static constexpr int Gen4PerDir[Rides] = { 4, 1 }, Gen5PerDir[Rides] = { 3, 1 }; // (the bike's frames a direction, then Surf's)
    std::vector<uint32_t> Texels[2]; // Frames * Size * Size each
    std::vector<uint32_t> RideTexels[Rides][2]; // on a bike, surfing: RideFrames * Size * Size each, or none
    static constexpr int Gen5Frames = 24;
    static constexpr size_t Gen5ConfigSize = 28, Gen5ConfigRes = 16;
    static constexpr int FollowFrames = 8;
    struct Follow
    {
        int size = 0;
        std::vector<uint32_t> texels; // FollowFrames * size * size, or none (not in the ROM)
    };
    std::vector<uint8_t> FollowNarc;
    std::map<int, Follow> Followers; // (by MpState::lead, read the first time one is drawn)

    // The patched Black 2 or White 2's (LoadPatchFollowersBeside).
    static constexpr uint32_t VanillaCodes = 1008; // the model table's codes in the games as sold
    struct PatchMon
    {
        uint16_t species, kind, file; // its form << 8 | its gender (0 male, 1 female, 2 either), its texture file
    };
    std::map<uint16_t, std::vector<uint8_t>> PatchFiles; // the texture files of its a/0/4/8 the table names
    std::vector<PatchMon> PatchMons;  // its species table, the ids made texture files

    // Boundless Black 2's (LoadHackFollowers).
    static constexpr int HackForms = 201, HackWords = 34, HackFirstFile = 975; // (species 0 to 1087)
    uint16_t HackFormKeys[HackForms] = {}, HackBefore[HackWords] = {};
    uint32_t HackBits[HackWords] = {};
    std::vector<uint8_t> HackNarc;
    static int Popcount(uint32_t v) { int n = 0; for (; v; v &= v - 1) n++; return n; }
    // Its sprite's number (-1: none), as the hack's arm9 counts them: the species before it that
    // have one, and the forms before it that have theirs.
    int HackFollower(int species, int form) const
    {
        if (species <= 0 || species >= HackWords * 32 || form < 0 || form > 31) return -1;
        const uint32_t word = HackBits[species >> 5];
        const int own = word >> (species & 31) & 1, key = species << 5 | form;
        const int base = HackBefore[species >> 5] + Popcount(word & ((1u << (species & 31)) - 1));
        const int formsBefore = (int)(std::lower_bound(std::begin(HackFormKeys), std::end(HackFormKeys), key) - std::begin(HackFormKeys));
        if (form == 0) return own ? base + formsBefore : -1;
        return formsBefore < HackForms && HackFormKeys[formsBefore] == key ? own + base + formsBefore : -1;
    }

    // The species table in the patch's overlays (the last ones first: the patch's own is last).
    static bool PatchTable(const std::string& romPath, const std::map<uint16_t, uint16_t>& files, std::vector<PatchMon>& out)
    {
        FILE* f = fopen(romPath.c_str(), "rb");
        if (!f) return false;
        std::vector<uint8_t> head, overlays, fat, d;
        const bool ok = Read(f, 0, 0x200, head) && Read(f, U32(head, 0x50), U32(head, 0x54), overlays) &&
                        Read(f, U32(head, 0x48), U32(head, 0x4C), fat);
        static const uint8_t bulbasaur[] = { 1, 0, 2, 0, 0x00, 0x10, 2, 0, 2, 0, 0x01, 0x10 }; // (1, 2, 0x1000), (2, 2, 0x1001)
        for (size_t n = ok ? overlays.size() / 32 : 0; n-- > 0 && out.empty();)
        {
            const size_t file = U32(overlays, n * 32 + 24);
            const uint32_t start = U32(fat, file * 8), end = U32(fat, file * 8 + 4);
            if (file * 8 + 8 > fat.size() || end <= start || end - start > (4u << 20) || !Read(f, start, end - start, d)) continue;
            if (U32(overlays, n * 32 + 28) >> 24 & 1) d = Unpack(d);
            const auto at = std::search(d.begin(), d.end(), std::begin(bulbasaur), std::end(bulbasaur));
            for (size_t i = (size_t)(at - d.begin()), id = 0x1000; at != d.end() && i + 6 <= d.size(); i += 6, id++)
            {
                const uint16_t species = U16(d, i), kind = U16(d, i + 2);
                const auto found = files.find(U16(d, i + 4));
                if (species < 1 || species > 700 || (kind & 0xFF) > 2 || U16(d, i + 4) != id || found == files.end()) break;
                out.push_back({ species, kind, found->second });
            }
        }
        fclose(f);
        return out.size() >= 649;
    }
    // An overlay as the DS loads it: packed from its end backwards (the footer: the packed part's
    // size, the footer's, and how much longer it unpacks), the rest as it is. Empty if it cannot be.
    static std::vector<uint8_t> Unpack(std::vector<uint8_t> d)
    {
        if (d.size() < 8) return {};
        const uint32_t footer = U32(d, d.size() - 8), grows = U32(d, d.size() - 4);
        const size_t packed = footer & 0xFFFFFF, own = footer >> 24, size = d.size();
        if (own < 8 || packed > size || own > packed || grows > (8u << 20)) return {};
        size_t src = size - own, dst = size + grows;
        const size_t limit = size - packed;
        d.resize(size + grows);
        while (src > limit)
        {
            uint8_t flags = d[--src];
            for (int b = 0; b < 8 && src > limit; b++, flags <<= 1)
            {
                if (!(flags & 0x80))
                {
                    if (dst == 0) return {};
                    d[--dst] = d[--src];
                    continue;
                }
                if (src < limit + 2) return {};
                src -= 2;
                const int v = d[src] | d[src + 1] << 8, length = (v >> 12) + 3;
                const size_t back = (size_t)(v & 0xFFF) + 3;
                for (int k = 0; k < length; k++, dst--)
                    if (dst == 0 || dst - 1 + back >= d.size()) return {};
                    else d[dst - 1] = d[dst - 1 + back];
            }
        }
        return d;
    }
    // Its entry for this species: the form's, the gender's among them, else the species' first.
    const PatchMon* PatchFor(int species, int form, bool female) const
    {
        const PatchMon* best = nullptr;
        int bestScore = -1;
        for (const PatchMon& m : PatchMons)
        {
            if (m.species != species) continue;
            const int gender = m.kind & 0xFF;
            const int score = ((m.kind >> 8) == form ? 2 : 0) + (gender == 2 || gender == (female ? 1 : 0) ? 1 : 0);
            if (score > bestScore) best = &m, bestScore = score;
        }
        return best;
    }
    // The patch's sprite as HeartGold's 8 frames: 8 of its own (up, down, left, right) or 6 (up,
    // down, left), right then being left turned round, or Boundless Black 2's 12. One palette: no
    // shiny colours (the hack's are in a file of their own).
    static bool DecodePatchFollower(const std::vector<uint8_t>& t, Follow& out)
    {
        const std::vector<Entry> textures = Dict(t, U16(t, 0x0E)), palettes = Dict(t, U32(t, 0x34));
        uint32_t colours[16];
        const int count = (int)textures.size();
        if ((count != 6 && count != FollowFrames && count != 12) || palettes.empty() || !Palette(t, palettes[0], colours)) return false;
        out = Follow();
        for (const Entry& e : textures)
        {
            const size_t dot = e.name.rfind('.');
            int frame = dot == std::string::npos ? -1 : atoi(e.name.c_str() + dot + 1);
            const uint32_t params = U32(t, e.data);
            const size_t at = U32(t, 0x14) + ((size_t)(params & 0xFFFF) << 3);
            const int w = 8 << ((params >> 20) & 7), h = 8 << ((params >> 23) & 7), format = (params >> 26) & 7;
            if (count == 12 && frame >= 0 && frame < 12) // (Boundless Black 2's largest: three steps a direction, two kept)
            {
                if (frame % 3 == 2) continue;
                frame = frame / 3 * 2 + frame % 3;
            }
            if (frame < 0 || frame >= count || w != h || (w != 32 && w != 64) || format != 3 || (out.size && w != out.size) ||
                at + (size_t)w * w / 2 > t.size())
                return false;
            out.size = w;
            out.texels.resize((size_t)FollowFrames * w * w);
            for (int copy = 0; copy < (count == 6 && frame >= 4 ? 2 : 1); copy++) // (left, and right turned round)
            {
                uint32_t* to = out.texels.data() + (size_t)(frame + copy * 2) * w * w;
                for (int i = 0; i < w * w; i++)
                {
                    const int x = copy ? w - 1 - i % w : i % w;
                    to[i / w * w + x] = colours[(t[at + i / 2] >> ((i & 1) * 4)) & 15];
                }
            }
        }
        return true;
    }

    // The walking Pokemon's file in the archive (-1: none): the games' tables (0x020FE8D4 on in
    // the arm9) give each species one file, one more for its females (these) or one a form (Pichu's
    // spiky ear, Unown's letters, ...): Castform's and Cherrim's forms have none.
    static int FollowerMember(int species, int form, bool female)
    {
        static const int females[] = { 3, 25, 154, 202, 208, 214, 415, 443, 444, 445, 449, 450 };
        static const int forms[][2] = { { 172, 1 }, { 201, 27 }, { 386, 3 }, { 412, 2 }, { 413, 2 }, { 422, 1 },
                                        { 423, 1 }, { 479, 5 }, { 487, 1 }, { 492, 1 }, { 493, 17 } };
        const auto hasFemale = [&](int s) { return std::find(std::begin(females), std::end(females), s) != std::end(females); };
        const auto formCount = [&](int s) {
            for (const auto& f : forms)
                if (f[0] == s) return f[1];
            return 0;
        };
        if (species < 1 || species > 493) return -1;
        int member = 297;
        for (int s = 1; s < species; s++) member += 1 + formCount(s) + (hasFemale(s) ? 1 : 0);
        return member + (hasFemale(species) ? (female ? 1 : 0) : form <= formCount(species) ? form : 0);
    }
    // Its 8 frames (in the order of its dictionary: .1, .10 to .16), 32 or 64 texels a side.
    static bool DecodeFollower(const std::vector<uint8_t>& t, bool shiny, Follow& out)
    {
        const std::vector<Entry> textures = Dict(t, U16(t, 0x0E)), palettes = Dict(t, U32(t, 0x34));
        uint32_t colours[16];
        if (textures.size() < FollowFrames || palettes.empty() || !Palette(t, palettes[shiny && palettes.size() > 1 ? 1 : 0], colours))
            return false;
        for (int f = 0; f < FollowFrames; f++)
        {
            const uint32_t params = U32(t, textures[f].data);
            const size_t at = U32(t, 0x14) + ((size_t)(params & 0xFFFF) << 3);
            const int w = 8 << ((params >> 20) & 7), h = 8 << ((params >> 23) & 7), format = (params >> 26) & 7;
            if (w != h || (w != 32 && w != 64) || format != 3 || (f && w != out.size) || at + (size_t)w * w / 2 > t.size())
                return false;
            out.size = w;
            out.texels.resize((size_t)FollowFrames * w * w);
            for (int i = 0; i < w * w; i++)
                out.texels[(size_t)f * w * w + i] = colours[(t[at + i / 2] >> ((i & 1) * 4)) & 15];
        }
        return true;
    }

    static uint32_t U32(const std::vector<uint8_t>& d, size_t o)
    {
        return o + 4 <= d.size() ? d[o] | d[o + 1] << 8 | d[o + 2] << 16 | (uint32_t)d[o + 3] << 24 : 0;
    }
    static uint16_t U16(const std::vector<uint8_t>& d, size_t o) { return o + 2 <= d.size() ? (uint16_t)(d[o] | d[o + 1] << 8) : 0; }

    static bool Read(FILE* f, uint32_t at, uint32_t size, std::vector<uint8_t>& out)
    {
        out.resize(size);
        return size && fseek(f, (long)at, SEEK_SET) == 0 && fread(out.data(), 1, size, f) == size;
    }

    // The ROM's file `path` (its number in the allocation table), walking the name table.
    static int FindFile(const std::vector<uint8_t>& fnt, int dir, const std::string& path, int depth)
    {
        if (depth > 8) return -1;
        size_t p = U32(fnt, (size_t)(dir & 0xFFF) * 8);
        int id = U16(fnt, (size_t)(dir & 0xFFF) * 8 + 4);
        const size_t slash = path.find('/');
        const std::string part = path.substr(0, slash);
        while (p < fnt.size() && fnt[p])
        {
            const int kind = fnt[p], n = kind & 0x7F;
            if (p + 1 + n > fnt.size()) return -1;
            const std::string name((const char*)&fnt[p + 1], n);
            p += 1 + n;
            if (kind & 0x80)
            {
                const int sub = U16(fnt, p);
                p += 2;
                if (name == part && slash != std::string::npos) return FindFile(fnt, sub, path.substr(slash + 1), depth + 1);
            }
            else
            {
                if (name == part && slash == std::string::npos) return id;
                id++;
            }
        }
        return -1;
    }

    // A texture file's dictionary (its textures or its palettes): each entry's data and name.
    struct Entry
    {
        size_t data;
        std::string name;
    };
    static std::vector<Entry> Dict(const std::vector<uint8_t>& t, size_t off)
    {
        std::vector<Entry> out;
        if (off + 8 > t.size()) return out;
        const size_t count = t[off + 1], size = U16(t, off + 2), entries = off + U16(t, off + 6), entrySize = U16(t, entries);
        if (off + size > t.size() || entries + 4 + count * entrySize > t.size() || count * 16 > size) return out;
        for (size_t i = 0; i < count; i++)
        {
            const size_t name = off + size - (count - i) * 16;
            size_t n = 0;
            while (n < 16 && t[name + n]) n++;
            out.push_back({ entries + 4 + i * entrySize, std::string((const char*)&t[name], n) });
        }
        return out;
    }

    // Whether the frames' numbers start at 0 (Black 2's) or 1 (Black's).
    static bool FromZero(const std::vector<Entry>& textures, const std::string& base)
    {
        return std::any_of(textures.begin(), textures.end(), [&](const Entry& e) { return e.name == base + ".0"; });
    }
    // Black's or Black 2's object `code`: its texture file's TEX0 block, its textures and their names' base.
    static bool Gen5Model(const std::vector<uint8_t>& table, const std::vector<uint8_t>& narc, uint16_t code,
                          std::vector<uint8_t>& t, std::vector<Entry>& textures, std::string& base)
    {
        std::vector<uint8_t> file;
        const size_t at = 4 + (size_t)code * Gen5ConfigSize + Gen5ConfigRes;
        if (at + 2 > table.size() || !NarcMember(narc, U16(table, at), file) || !Tex0(file, 0, file.size(), t)) return false;
        textures = Dict(t, U16(t, 0x0E));
        if (textures.empty()) return false;
        base = textures[0].name.substr(0, textures[0].name.find('.'));
        return true;
    }

    // RideFrames frames, four a direction (standing, a step, standing, the other step), from `from`'s
    // `perDir` a direction: four as they are, three (standing, a step, the other step) or one.
    static std::vector<uint32_t> Fours(const std::vector<uint32_t>& from, int perDir)
    {
        std::vector<uint32_t> out((size_t)RideFrames * Size * Size);
        for (int f = 0; f < RideFrames; f++)
        {
            const int step = perDir == 4 ? f % 4 : perDir == 3 ? (f % 4 == 3 ? 2 : f % 2) : 0;
            std::copy_n(from.begin() + (size_t)(f / 4 * perDir + step) * Size * Size, Size * Size, out.begin() + (size_t)f * Size * Size);
        }
        return out;
    }

    // The character called `base` among the archive's texture files, its first `frames` frames
    // decoded into `out`.
    static bool FromNarc(const std::vector<uint8_t>& narc, const std::string& base, std::vector<uint32_t>& out, int frames = Frames)
    {
        if (narc.size() < 16 || memcmp(narc.data(), "NARC", 4) != 0) return false;
        const size_t btaf = U16(narc, 12), count = U16(narc, btaf + 8);
        const size_t btnf = btaf + U32(narc, btaf + 4), gmif = btnf + U32(narc, btnf + 4) + 8;
        if (btaf + 12 + count * 8 > narc.size() || memcmp(&narc[btaf], "BTAF", 4) != 0) return false;
        std::vector<uint8_t> t;
        for (size_t m = 0; m < count; m++)
        {
            const size_t start = gmif + U32(narc, btaf + 12 + m * 8), end = gmif + U32(narc, btaf + 16 + m * 8);
            if (!Tex0(narc, start, end, t)) continue;
            const std::vector<Entry> textures = Dict(t, U16(t, 0x0E));
            if (textures.empty() || textures[0].name.compare(0, base.size() + 1, base + ".") != 0) continue;
            return Decode(t, textures, base, out, frames, 1);
        }
        return false;
    }
    // A texture file's (BTX0, from `start` to `end` of `d`) TEX0 block, or false.
    static bool Tex0(const std::vector<uint8_t>& d, size_t start, size_t end, std::vector<uint8_t>& t)
    {
        if (end > d.size() || end <= start + 0x14 || memcmp(&d[start], "BTX0", 4) != 0) return false;
        const size_t tex0 = start + U32(d, start + 0x10);
        if (tex0 + 0x3C > end) return false;
        t.assign(d.begin() + tex0, d.begin() + end);
        return true;
    }

    // A 16-colour palette of the texture file, as ARGB (colour 0 see-through).
    static bool Palette(const std::vector<uint8_t>& t, const Entry& palette, uint32_t (&colours)[16])
    {
        const size_t pal = U32(t, 0x38) + ((size_t)U16(t, palette.data) << 3);
        if (pal + 32 > t.size()) return false;
        for (int i = 0; i < 16; i++)
        {
            const uint32_t c = U16(t, pal + i * 2);
            const uint32_t r = (c & 31) * 255 / 31, g = ((c >> 5) & 31) * 255 / 31, b = ((c >> 10) & 31) * 255 / 31;
            colours[i] = i == 0 ? 0 : 0xFF000000 | r << 16 | g << 8 | b;
        }
        return true;
    }

    // Its 16-colour palette and `count` frames, each where its name's number says (from `first`).
    static bool Decode(const std::vector<uint8_t>& t, const std::vector<Entry>& textures, const std::string& base,
                       std::vector<uint32_t>& out, int count, int first)
    {
        const std::vector<Entry> palettes = Dict(t, U32(t, 0x34));
        uint32_t colours[16];
        if (palettes.empty() || !Palette(t, palettes[0], colours)) return false;
        out.assign((size_t)count * Size * Size, 0);
        int found = 0;
        for (const Entry& e : textures)
        {
            if (e.name.size() <= base.size()) continue;
            const int frame = atoi(e.name.c_str() + base.size() + 1) - first;
            const uint32_t params = U32(t, e.data);
            const size_t at = U32(t, 0x14) + ((size_t)(params & 0xFFFF) << 3);
            const int w = 8 << ((params >> 20) & 7), h = 8 << ((params >> 23) & 7), format = (params >> 26) & 7;
            if (frame < 0 || frame >= count || w != Size || h != Size || format != 3 || at + Size * Size / 2 > t.size())
                continue;
            for (int i = 0; i < Size * Size; i++)
                out[(size_t)frame * Size * Size + i] = colours[(t[at + i / 2] >> ((i & 1) * 4)) & 15];
            found++;
        }
        return found == count;
    }
};
