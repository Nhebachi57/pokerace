// PokeRace: Black 2 and White 2's Pal Pad filled by the race, and their Wi-Fi profile kept from one
// save to the next, so that duellists find each other in the Wi-Fi Club (mp_give.h takes them
// there) without typing friend codes, and keep their code with the next race's new ROM.
//
// The game's WifiList (GameData_GetWifiList; save block 0x1E), as the Pal Pad of a raced save shows:
// - its own DWCUserData, 0x40 bytes: +0x00 its size, +0x1C the GameSpy profile id (0 till the
//   first Wi-Fi connection), +0x24 the game code (Black 2's "JARI" in memory), +0x3C a CRC;
// - 32 friends of 12 bytes at +0x40: a code typed in is 0x1000, then the 8-byte friend key, whose
//   low half is the friend's profile id (a friend met online: 0x1F800 or 0xF800, then the id);
// - 32 records of 0x30 at +0x1C0: the name in UTF-16, ended by 0xFFFF; +0x2F 2 for a code typed in.
//
// Each frame of the field (Frame):
// - Keep: a profile is kept beside the console's firmware (MpWifi::Beside), and given back to a
//   save that has none yet (a new game, a new ROM): the friend code goes with the profile, and the
//   console's firmware, kept too, is the one it was made with. A save's own profile is never
//   replaced.
// - the profile sent to the relay ({"t":"wifi"}, again on each connection: pokerace/palpad.py),
//   which sends back the others' friend keys ({"t":"palpad"}, MpLink::PalPad);
// - Add: those the Pal Pad lacks written in it, as the Pal Pad writes a code typed in. The
//   friendship is confirmed the first time both games are online together: at the duel, in the
//   Club.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "funcwatch.h"
#include "mp_game.h"
#include "mp_net.h"
#include "mp_wifi.h"

class MpPalPad
{
public:
    void Init(const std::string& code, FuncWatch* fw, MpGame& game)
    {
        Game = &game;
        if (!fw || code.compare(0, 2, "IR") != 0) return;
        const int f = fw->Find("GameData_GetWifiList");
        if (f < 0) return;
        Func = fw->Get(f).addr;
        KeptPath = MpWifi::Beside("wfc-profile-" + code.substr(0, 4) + ".bin");
        On = true;
    }
    bool Can() const { return On; }

    // While the field is up (`session`: the link's connection, MpLink::SessionCount).
    void Frame(MpLink& link, int session)
    {
        const uint32_t list = List();
        if (!On || !list) return;
        Keep(list);
        const uint32_t pid = Game->Read32(list + ProfileId), gc = Game->Read32(list + GameCode);
        if (session && pid && (pid != SentPid || session != SentSession))
        {
            link.Send("{\"t\":\"wifi\",\"pid\":" + std::to_string(pid) + ",\"gc\":" + std::to_string(gc) + "}\n");
            SentPid = pid;
            SentSession = session;
        }
        std::string friends;
        const int count = link.PalPad(friends);
        if (count == AddedCount) return;
        AddedCount = count;
        Add(list, pid, friends);
    }

private:
    static constexpr uint32_t UserDataSize = 0x40, ProfileId = 0x1C, GameCode = 0x24;
    static constexpr uint32_t Friends = 0x40, FriendSize = 12, Records = 0x1C0, RecordSize = 0x30, Slots = 32;
    static constexpr uint32_t TypedIn = 0x1000;  // (a friend's first word: a code typed in the Pal Pad)
    static constexpr uint32_t RecordTypedIn = 0x02000000; // (a record's word +0x2C: +0x2F 2)
    static constexpr size_t NameChars = 7;

    // The WifiList, or 0: GameData_GetWifiList is `ldr r0, [r0, #offset]` (mov, lsl, ldr, bx lr),
    // read from the game's code so that each version's offset is its own.
    uint32_t List() const
    {
        const uint32_t gd = Game->Gen5.GameData();
        if (!gd) return 0;
        const uint32_t w0 = Game->Read32(Func), w1 = Game->Read32(Func + 4);
        if ((w0 & 0xFF00) != 0x2100 || (w0 >> 16 & 0xF83F) != 0x0009 || w1 != 0x47705840) return 0;
        const uint32_t list = Game->Read32(gd + ((w0 & 0xFF) << (w0 >> 22 & 31)));
        return Game->InRam(list) ? list : 0;
    }

    void Keep(uint32_t list)
    {
        if (KeptPath.empty() || KeepFailed) return;
        std::vector<uint8_t> now(UserDataSize);
        for (uint32_t i = 0; i < UserDataSize; i += 4)
        {
            const uint32_t w = Game->Read32(list + i);
            for (int b = 0; b < 4; b++) now[i + b] = (uint8_t)(w >> (8 * b));
        }
        if (!Loaded)
        {
            Loaded = true;
            if (FILE* f = fopen(KeptPath.c_str(), "rb"))
            {
                std::vector<uint8_t> d(UserDataSize + 1);
                const size_t n = fread(d.data(), 1, d.size(), f);
                fclose(f);
                d.resize(n);
                if (n == UserDataSize && Word(d, 0) == UserDataSize && Word(d, ProfileId)) Kept = d;
                else fprintf(stderr, "[pokerace] palpad: %s is not a Wi-Fi profile, not used\n", KeptPath.c_str());
            }
        }
        if (!Word(now, ProfileId))
        {
            // (A save without a profile yet: the kept one, once. If the game clears it again, as
            // its "erase this system's Wi-Fi information" does, it stays cleared.)
            if (Kept.empty() || Restored) return;
            Restored = true;
            for (uint32_t i = 0; i < UserDataSize; i += 4) Game->Write32(list + i, Word(Kept, i));
            fprintf(stderr, "[pokerace] palpad: the kept Wi-Fi profile %u given to this save\n", Word(Kept, ProfileId));
            return;
        }
        if (now == Kept) return;
        FILE* f = fopen(KeptPath.c_str(), "wb");
        const bool written = f && fwrite(now.data(), 1, now.size(), f) == now.size();
        if ((f && fclose(f) != 0) || !written)
        {
            fprintf(stderr, "[pokerace] palpad: cannot write %s\n", KeptPath.c_str());
            KeepFailed = true;
            return;
        }
        Kept = now;
        fprintf(stderr, "[pokerace] palpad: this save's Wi-Fi profile %u kept in %s\n", Word(now, ProfileId), KeptPath.c_str());
    }

    // The relay's "NAME:KEY|NAME:KEY": each friend key the Pal Pad lacks, in its first free place.
    void Add(uint32_t list, uint32_t self, const std::string& friends)
    {
        size_t at = 0;
        while (at < friends.size())
        {
            size_t end = friends.find('|', at);
            if (end == std::string::npos) end = friends.size();
            const std::string one = friends.substr(at, end - at);
            at = end + 1;
            const size_t colon = one.rfind(':');
            if (colon == std::string::npos) continue;
            const uint64_t key = strtoull(one.c_str() + colon + 1, nullptr, 10);
            const uint32_t pid = (uint32_t)key;
            if (!pid || pid == self || Known(list, pid)) continue;
            const int slot = FreeSlot(list);
            const std::string name = one.substr(0, colon);
            if (slot < 0)
            {
                fprintf(stderr, "[pokerace] palpad: no free place for %s\n", name.c_str());
                return;
            }
            const uint32_t f = list + Friends + FriendSize * slot, r = list + Records + RecordSize * slot;
            for (uint32_t i = 0; i < RecordSize; i += 4) Game->Write32(r + i, 0);
            size_t n = 0;
            for (unsigned char c : name)
                if (c >= 0x20 && c < 0x7F && n < NameChars) Game->Write16(r + 2 * n++, c);
            Game->Write16(r + 2 * n, 0xFFFF);
            Game->Write32(r + 0x2C, RecordTypedIn);
            Game->Write32(f, TypedIn);
            Game->Write32(f + 4, pid);
            Game->Write32(f + 8, (uint32_t)(key >> 32));
            fprintf(stderr, "[pokerace] palpad: %s added in place %d\n", name.c_str(), slot + 1);
        }
    }
    // Whether the Pal Pad has this profile already (typed in or met online: the second word).
    bool Known(uint32_t list, uint32_t pid) const
    {
        for (uint32_t i = 0; i < Slots; i++)
        {
            const uint32_t f = list + Friends + FriendSize * i;
            if (Game->Read32(f) && Game->Read32(f + 4) == pid) return true;
        }
        return false;
    }
    int FreeSlot(uint32_t list) const
    {
        for (uint32_t i = 0; i < Slots; i++)
        {
            const uint32_t f = list + Friends + FriendSize * i;
            if (!Game->Read32(f) && !Game->Read32(f + 4) && !Game->Read32(f + 8)) return (int)i;
        }
        return -1;
    }
    static uint32_t Word(const std::vector<uint8_t>& d, uint32_t at)
    {
        return d[at] | d[at + 1] << 8 | d[at + 2] << 16 | (uint32_t)d[at + 3] << 24;
    }

    MpGame* Game = nullptr;
    bool On = false;
    uint32_t Func = 0;
    std::string KeptPath;
    std::vector<uint8_t> Kept; // (the profile kept, as on disk)
    bool Loaded = false, Restored = false, KeepFailed = false;
    uint32_t SentPid = 0;
    int SentSession = 0, AddedCount = 0;
};
