#pragma once
// The game's sound archive (SDAT), read from the ROM for the music at normal speed while the
// game runs faster (music_mirror.h): its sequences, instrument banks and wave archives, which
// sequences are music (background tunes, not sound effects, cries or fanfares), and which one
// the game's sound driver is playing, from the sequence data it has loaded.
//
// Layouts from GBATEK and the decompiled driver (pret/pokediamond, arm7/lib).

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

namespace Music
{

inline uint16_t U16(const uint8_t* p) { return (uint16_t)(p[0] | p[1] << 8); }
inline uint32_t U32(const uint8_t* p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

// One wave (SWAV), decoded to 16-bit samples, with one more sample after the end for the
// interpolation (the loop's first one, or silence).
struct Wave
{
    std::vector<int16_t> data;
    uint32_t loopStart = 0, end = 0;
    bool loop = false;
    uint16_t timer = 0; // the hardware timer at the instrument's root key
};

struct SeqInfo
{
    uint16_t file = 0, bank = 0;
    uint8_t volume = 0, channelPrio = 0, playerPrio = 0, player = 0;
    bool music = false;
    std::string name;
};

class Sdat
{
public:
    // From the ROM: the biggest file of its file table that is an SDAT. False if none.
    bool Load(const uint8_t* rom, uint32_t romSize)
    {
        Clear();
        if (!rom || romSize < 0x200) return false;
        const uint32_t fat = U32(rom + 0x48), fatSize = U32(rom + 0x4C);
        if (fat >= romSize || fatSize > romSize - fat) return false;
        for (uint32_t e = 0; e + 8 <= fatSize; e += 8)
        {
            const uint32_t start = U32(rom + fat + e), end = U32(rom + fat + e + 4);
            if (start >= end || end > romSize || end - start < 0x40 || end - start <= Size) continue;
            if (memcmp(rom + start, "SDAT\xFF\xFE\x00\x01", 8) == 0) D = rom + start, Size = end - start;
        }
        return D && Parse();
    }
    bool Ok() const { return D != nullptr; }

    // A file of the archive (nullptr and 0 if it is not there).
    const uint8_t* File(uint32_t id, uint32_t& size) const
    {
        size = 0;
        if (id >= Fat.size() || !Fat[id].second) return nullptr;
        size = Fat[id].second;
        return D + Fat[id].first;
    }

    // A sequence's data, as the driver's tracks see it (after the SSEQ header).
    const uint8_t* SeqData(int seq, uint32_t& size) const
    {
        size = 0;
        if (seq < 0 || seq >= (int)Seqs.size()) return nullptr;
        uint32_t fsize;
        const uint8_t* f = File(Seqs[seq].file, fsize);
        if (!f || fsize < 0x1C) return nullptr;
        const uint32_t off = U32(f + 0x18);
        if (off >= fsize) return nullptr;
        size = fsize - off;
        return f + off;
    }

    // An instrument bank's file (SBNK) and its four wave archives' files (0xFFFF: none).
    const uint8_t* Bank(int bank, uint32_t& size, uint16_t arcFiles[4]) const
    {
        size = 0;
        if (bank < 0 || bank >= (int)Banks.size() || !Banks[bank].ok) return nullptr;
        for (int i = 0; i < 4; i++)
        {
            const uint16_t a = Banks[bank].arcs[i];
            arcFiles[i] = a < WaveArcs.size() ? WaveArcs[a] : 0xFFFF;
        }
        return File(Banks[bank].file, size);
    }

    // The music sequence whose data the game has at seq (avail bytes readable there), told
    // apart from others with the same data by its bank (the game's copy at bank, bankAvail
    // bytes): -1 if it is not music.
    int FindMusic(const uint8_t* seq, uint32_t avail, const uint8_t* bank, uint32_t bankAvail) const
    {
        if (!seq || avail < KeyLen) return -1;
        auto it = ByStart.find(std::string((const char*)seq, KeyLen));
        if (it == ByStart.end()) return -1;
        int found = -1;
        for (int s : it->second)
        {
            uint32_t size;
            const uint8_t* d = SeqData(s, size);
            const uint32_t n = std::min({ size, avail, CompareLen });
            if (memcmp(d, seq, n) != 0) continue;
            if (found < 0) found = s;
            // (Several entries may share one file with different banks: the bank's instrument
            // table, which the driver does not change, tells them apart.)
            uint16_t arcs[4];
            uint32_t bsize;
            const uint8_t* b = Bank(Seqs[s].bank, bsize, arcs);
            if (b && bank && bsize > 0x3C && bankAvail > 0x3C)
            {
                const uint32_t m = std::min({ bsize, bankAvail, CompareLen }) - 0x38;
                if (memcmp(b + 0x38, bank + 0x38, m) == 0) return s;
            }
        }
        return found;
    }

    // A decoded wave of a wave archive's file (cached; nullptr if it is not there).
    const Wave* GetWave(uint16_t arcFile, uint32_t index)
    {
        const uint64_t key = (uint64_t)arcFile << 32 | index;
        auto it = Waves.find(key);
        if (it != Waves.end()) return it->second.data.empty() ? nullptr : &it->second;
        Wave& w = Waves[key];
        uint32_t size;
        const uint8_t* a = File(arcFile, size);
        if (!a || size < 0x3C || index >= U32(a + 0x38) || 0x3C + 4 * (uint64_t)index + 4 > size) return nullptr;
        const uint32_t off = U32(a + 0x3C + 4 * index);
        if (off == 0 || off + 12 > size) return nullptr;
        Decode(a + off, size - off, w);
        return w.data.empty() ? nullptr : &w;
    }

    std::vector<SeqInfo> Seqs;

private:
    static constexpr uint32_t KeyLen = 16, CompareLen = 4096;

    struct BankInfo
    {
        bool ok = false;
        uint16_t file = 0, arcs[4] = {};
    };

    const uint8_t* D = nullptr;
    uint32_t Size = 0;
    std::vector<std::pair<uint32_t, uint32_t>> Fat;
    std::vector<BankInfo> Banks;
    std::vector<uint16_t> WaveArcs;
    std::unordered_map<std::string, std::vector<int>> ByStart;
    std::unordered_map<uint64_t, Wave> Waves;

    void Clear()
    {
        D = nullptr;
        Size = 0;
        Fat.clear();
        Banks.clear();
        WaveArcs.clear();
        Seqs.clear();
        ByStart.clear();
        Waves.clear();
    }

    // A record's entries (offsets from the block's start; 0: an empty entry).
    std::vector<uint32_t> Entries(uint32_t block, int kind) const
    {
        std::vector<uint32_t> out;
        if (!block || (uint64_t)block + 8 + 4 * kind + 4 > Size) return out;
        const uint32_t rec = block + U32(D + block + 8 + 4 * kind);
        if ((uint64_t)rec + 4 > Size) return out;
        const uint32_t n = U32(D + rec);
        for (uint32_t i = 0; i < n && (uint64_t)rec + 8 + 4 * i <= Size; i++) out.push_back(U32(D + rec + 4 + 4 * i));
        return out;
    }

    std::string Name(uint32_t symb, uint32_t off) const
    {
        if (!symb || !off || (uint64_t)symb + off >= Size) return "";
        const char* s = (const char*)D + symb + off;
        return std::string(s, strnlen(s, std::min<uint32_t>(64, Size - symb - off)));
    }

    bool Parse()
    {
        const uint32_t symb = U32(D + 0x10), info = U32(D + 0x18), fat = U32(D + 0x20);
        if (!info || info >= Size || !fat || (uint64_t)fat + 12 > Size)
        {
            D = nullptr;
            return false;
        }
        for (uint32_t i = 0, n = U32(D + fat + 8); i < n && (uint64_t)fat + 12 + 16 * i + 8 <= Size; i++)
        {
            const uint32_t off = U32(D + fat + 12 + 16 * i), size = U32(D + fat + 16 + 16 * i);
            Fat.push_back(off < Size && size <= Size - off ? std::make_pair(off, size) : std::make_pair(0u, 0u));
        }
        // Music is what plays on a BGM or FIELD player (the names Pokemon's sound archives give
        // them), less its fanfares (ME), cries (PV) and sound effects (SE).
        std::vector<std::string> playerNames;
        for (uint32_t o : Entries(symb, 4)) playerNames.push_back(Name(symb, o));
        const std::vector<uint32_t> seqNames = Entries(symb, 0);
        const std::vector<uint32_t> seqs = Entries(info, 0);
        for (size_t i = 0; i < seqs.size(); i++)
        {
            SeqInfo s;
            const uint64_t o = (uint64_t)info + seqs[i];
            if (seqs[i] && o + 10 <= Size)
            {
                s.file = U16(D + o);
                s.bank = U16(D + o + 4);
                s.volume = D[o + 6];
                s.channelPrio = D[o + 7];
                s.playerPrio = D[o + 8];
                s.player = D[o + 9];
                s.name = i < seqNames.size() ? Name(symb, seqNames[i]) : "";
                const std::string p = s.player < playerNames.size() ? playerNames[s.player] : "";
                const bool musicPlayer = p.find("BGM") != std::string::npos || p.find("FIELD") != std::string::npos;
                auto starts = [&](const char* pre) { return s.name.rfind(pre, 0) == 0; };
                s.music = musicPlayer && !s.name.empty() && !starts("SEQ_ME") && !starts("SEQ_PV") && !starts("SEQ_SE");
            }
            Seqs.push_back(s);
        }
        for (uint32_t o : Entries(info, 2))
        {
            BankInfo b;
            if (o && (uint64_t)info + o + 12 <= Size)
            {
                b.ok = true;
                b.file = U16(D + info + o);
                for (int k = 0; k < 4; k++) b.arcs[k] = U16(D + info + o + 4 + 2 * k);
            }
            Banks.push_back(b);
        }
        for (uint32_t o : Entries(info, 3)) WaveArcs.push_back(o && (uint64_t)info + o + 2 <= Size ? U16(D + info + o) : 0xFFFF);
        for (int i = 0; i < (int)Seqs.size(); i++)
        {
            uint32_t size;
            const uint8_t* d = Seqs[i].music ? SeqData(i, size) : nullptr;
            if (d && size >= KeyLen) ByStart[std::string((const char*)d, KeyLen)].push_back(i);
        }
        return true;
    }

    // SWAV: format (0 PCM8, 1 PCM16, 2 IMA-ADPCM), loop flag, rate, timer, loop start and loop
    // length in 32-bit words, then the samples (ADPCM's first word: its starting state).
    static void Decode(const uint8_t* s, uint32_t avail, Wave& w)
    {
        const int format = s[0];
        w.loop = s[1] != 0;
        w.timer = U16(s + 4);
        const uint32_t loopWords = U16(s + 6), lenWords = U32(s + 8);
        const uint32_t bytes = (uint32_t)std::min<uint64_t>((uint64_t)(loopWords + (uint64_t)lenWords) * 4, avail - 12);
        const uint8_t* p = s + 12;
        std::vector<int16_t>& d = w.data;
        if (format == 0)
        {
            for (uint32_t i = 0; i < bytes; i++) d.push_back((int16_t)((int8_t)p[i] * 256));
            w.loopStart = loopWords * 4;
        }
        else if (format == 1)
        {
            for (uint32_t i = 0; i + 1 < bytes; i += 2) d.push_back((int16_t)U16(p + i));
            w.loopStart = loopWords * 2;
        }
        else if (format == 2)
        {
            static const int8_t indexTable[8] = { -1, -1, -1, -1, 2, 4, 6, 8 };
            static const uint16_t stepTable[89] = {
                7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73,
                80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494,
                544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499,
                2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
                11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767 };
            if (bytes < 4) return;
            int pred = (int16_t)U16(p), index = std::min<int>(U16(p + 2) & 0x7F, 88);
            for (uint32_t i = 4; i < bytes; i++)
                for (int nib : { p[i] & 15, p[i] >> 4 })
                {
                    const int step = stepTable[index];
                    int diff = step >> 3;
                    if (nib & 1) diff += step >> 2;
                    if (nib & 2) diff += step >> 1;
                    if (nib & 4) diff += step;
                    pred = std::clamp(nib & 8 ? pred - diff : pred + diff, -0x7FFF, 0x7FFF);
                    index = std::clamp(index + indexTable[nib & 7], 0, 88);
                    d.push_back((int16_t)pred);
                }
            w.loopStart = loopWords ? (loopWords - 1) * 8 : 0;
        }
        w.end = (uint32_t)d.size();
        if (w.end == 0) return;
        if (w.loopStart >= w.end) w.loop = false;
        const int16_t after = w.loop ? d[w.loopStart] : 0; // (copied first: push_back may move d)
        d.push_back(after);
    }
};

}
