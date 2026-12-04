// PokeRace on the fifth generation's engine (Black 2, White 2, Black and White): where the player
// is and what their save says, for the race's pages. Black and White lay all this out as their
// sequels do but for a few offsets (Game), read in their own code (aletheia's names); their
// functions MpGame watches carry Black 2's names in their tables (tools/bw1/aliases.txt).
//
// The game keeps its GameSystem behind a global pointer (pokebw2: include/system/game_system.h,
// g_GameSystem), which holds the GameData (src/system/game_data.c) and the field while it is up.
// The GameData has a PlayerState for each player of a link, the player's own the fifth
// (GAME_DATA_PLAYER_MINE), which the field brings up to date every frame (src/ov036/fieldmap.c,
// FieldPlayer_SyncState): its zone, its position (VecFx32, 16 * 4096 to a tile) and its facing.
// The money and the badges are the save's TrainerGameInfoSave block, found as the game finds a
// block (SaveControl_GetBlockPtr: its SaveData's data plus the block's offset in its table).
// The offsets are pokebw2's, as the game's own accessors read them (GSYS_GetGameData,
// GameData_GetPlayerState, GameData_GetPlayTime...): the same in both versions, whose global
// pointer only differs. The party is the GameData's PokeParty (include/pml/poke_party.h: its
// Pokemon laid out and encrypted as Gen 4's, but 0xDC bytes each), and a wild battle's Pokemon
// the party that BtlSetup_SetWildNormal is given (src/system/btl_setup.c). The other players are
// drawn through the field's camera (CameraAddr), as figures: no trainers' sprites yet. The race
// page's map is the overworld's grid (ReadMatrix: the GameData's MapMatrix, each chunk's zone).
// The save's vars and flags are its EventWork (the Teleport malus's partner, the race's revives);
// the zones' Fly flags come from the ROM (SetZones). MpGame hooks the game's own functions for the
// rest (Teleport, the Balls, the revives, the Hall of Fame).
#pragma once
#include <algorithm>
#include <array>
#include <bitset>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "NDS.h"
#include "funcwatch.h"
#include "mp_net.h"

class MpGen5
{
    friend class MpGive; // (the streak's legend: the GameData and the field's heap, mp_give.h)
    friend class MpPalPad; // (the Wi-Fi list, from the GameData: mp_palpad.h)
public:
    bool on = false;
    const char* name = "";

    // What differs between the games (Black's and White's from their own code, aletheia's names:
    // GAMESYSTEM_ProcInit's global, GAME_DATA_GetMapMatrix and _GetPlayTime, ZONEDATA's flags,
    // FLDMMDL_OpenObjCodeArc's table): the global GameSystem pointer; the GameData's MapMatrix and
    // PlayTime; where the EventWork's flags start (after its vars); FLAG_FOLLOWER, 0 where no partner
    // ever follows; the player's object codes and the archives of the model table and of their
    // textures (MpSprites::LoadGen5); whether the race pages have its maps (pokerace/townmap.py), and
    // whether a wild Pokemon's shiny lock may force a shiny (Black's has no such value); and where
    // the save file has its Pokedex (PKHeX's SAV5B2W2 and SAV5BW), the save's data in memory alike.
    struct Game
    {
        const char *code, *name;
        uint32_t gameSystem, mapMatrix, playTime, flags;
        uint16_t follower, hero, heroine;
        const char *modelTable, *models;
        bool map, shinyLock;
        uint32_t dex;
    };
    const Game* game = nullptr;

    // The game's table entry, if it has one; `fw` (its function table) tells when the field runs.
    void Init(const char* code, FuncWatch* fw, std::vector<std::string>& names, melonDS::NDS& nds)
    {
        static const Game games[] = {
            { "IREO", "Black 2", 0x021410F4, 0x1B0, 0x2F0, 0x35E, 0x966, 0xE7, 0xF0, "a/0/4/7", "a/0/4/8", true, true, 0x21400 },
            { "IRDO", "White 2", 0x02141134, 0x1B0, 0x2F0, 0x35E, 0x966, 0xE7, 0xF0, "a/0/4/7", "a/0/4/8", true, true, 0x21400 },
            { "IRBO", "Black", 0x02146248, 0x18C, 0x6AC, 0x27C, 0, 1, 4, "a/0/4/8", "a/0/4/9", true, false, 0x21600 },
            { "IRAO", "White", 0x02146268, 0x18C, 0x6AC, 0x27C, 0, 1, 4, "a/0/4/8", "a/0/4/9", true, false, 0x21600 } };
        for (const Game& g : games)
        {
            if (strcmp(code, g.code)) continue;
            Nds = &nds;
            Fw = fw;
            game = &g;
            GameSystem = g.gameSystem;
            // (The field's frame: FieldmapProc_Update runs every frame the overworld is up.)
            Hook = fw ? fw->Find("FieldmapProc_Update") : -1;
            if (Hook >= 0) names.push_back("FieldmapProc_Update");
            // (A wild battle set up: its Pokemon kept as they are given, EnteredWildSetup.)
            const int wild = fw ? fw->Find("BtlSetup_SetWildNormal") : -1;
            if (wild >= 0)
            {
                names.push_back("BtlSetup_SetWildNormal");
                fw->AddOnEnter(wild, &MpGen5::EnteredWildSetup, this);
            }
            KnowsWild = wild >= 0;
            on = true;
            name = g.name;
            fprintf(stderr, "[pokerace] %s: the player from the GameSystem at %08X\n", name, GameSystem);
            return;
        }
    }

    // The player now; false away from the overworld (a battle, a menu, the title screen).
    bool Read(MpState& s) const
    {
        const uint32_t gsys = on ? Read32(GameSystem) : 0;
        if (!InRam(gsys)) return false;
        const uint32_t gd = Read32(gsys + GsysGameData), field = Read32(gsys + GsysField);
        if (!InRam(gd) || !InRam(field) || (Hook >= 0 && !Fw->Ran(Hook, 2))) return false;
        const uint32_t p = gd + GdPlayer;
        if (!PartyLogged)
        {
            // (Once, for game.log: the party found, its capacity 6.)
            const uint32_t party = PartyAddr();
            fprintf(stderr, "[pokerace] %s: party at %08X, capacity %d, %d Pokemon\n", name, party, party ? (int)Read32(party) : -1,
                    party ? (int)Read32(party + 4) : -1);
            PartyLogged = true;
        }
        s.map = Read16(p + PlayerZone);
        s.fx = (int32_t)Read32(p + PlayerPos);
        s.fy = (int32_t)Read32(p + PlayerPos + 4);
        s.fz = (int32_t)Read32(p + PlayerPos + 8);
        auto tile = [](int32_t f) { return std::clamp(f >> 16, -32768, 32767); }; // (16 * 4096 to a tile)
        s.x = tile(s.fx);
        s.y = tile(s.fy);
        s.z = tile(s.fz);
        s.dir = Facing(Read16(p + PlayerRotation));
        s.gender = Read8(p + PlayerGender) & 1;
        s.mode = (int)(Read32(p + PlayerExState) & 15); // (walking, cycling, surfing...)
        s.field = 1;
        // (The overworld's grid is matrix 0, as in Gen 4; a gate, a house or Castelia City has its own.)
        const uint32_t mm = Read32(gd + game->mapMatrix);
        s.mx = InRam(mm) ? (int)std::min<uint32_t>(Read32(mm + MatrixId), 65535) : -1;
        // The badges won and the money (TrainerGameInfoSave: cash, then a bit for each badge).
        const uint32_t info = MoneyAddr();
        s.badges = info ? (int)std::bitset<8>(Read32(info + 4) & 0xFF).count() : -1; // (Unova's eight)
        s.money = info ? (int)std::min<uint32_t>(Read32(info), 999999) : -1;
        s.dex = DexSeen(gd); // (the bingo's "new species seen")
        // And the play time, in seconds (PlayTime: hours, minutes, seconds; the game stops at 999:59:59).
        const uint32_t pt = Read32(gd + game->playTime);
        if (InRam(pt))
            s.playtime = std::min((int)Read16(pt), 999) * 3600 + std::min((int)Read8(pt + 2), 59) * 60 + std::min((int)Read8(pt + 3), 59);
        // (The race's finish line: the Champion beaten, the game clear's event begun, MpGame's
        // EnteredGen5Clear; and how far the story is, from the badges.)
        const uint32_t party = PartyAddr();
        s.league = Cleared ? 1 : 0;
        s.progress = Progress(s.badges, party ? (int)Read32(party + 4) : 0, Cleared);
        return true;
    }

    // What this game tells the race (the caps' "has", pokerace/games.py's FEATURES), as JSON strings.
    // (The Nuzlocke's "encounters": the wild battles reported, the Balls refused against a Pokemon
    // it forbids catching, MpGame::EnteredGen5Balls.)
    std::string Has() const
    {
        if (!on) return "";
        return std::string("\"peers\",") + (game->map ? "\"map\"," : "") + "\"badges\",\"money\",\"playtime\",\"league\",\"progress\",\"party\"" +
               (KnowsWild ? ",\"encounters\"" : "");
    }

    bool Cleared = false; // the game clear in this game's run (MpGame::EnteredGen5Clear)

    // The species seen in a Pokedex at `dex` in main RAM (PKHeX's Zukan4 and Zukan5: a magic first,
    // the caught bits, then the seen ones): of the first `species`, those with their bit (species
    // 1 the first) in any of `regions` arrays of `size` bytes from `seen`; -1 without the magic.
    static int Seen(const melonDS::NDS& nds, uint32_t dex, uint32_t seen, int regions, uint32_t size, int species)
    {
        const auto byte = [&](uint32_t a) { return (uint32_t)nds.MainRAM[a & nds.MainRAMMask]; };
        if ((byte(dex) | byte(dex + 1) << 8 | byte(dex + 2) << 16 | byte(dex + 3) << 24) != DexMagic) return -1;
        int n = 0;
        for (int s = 0; s < species; s++)
        {
            uint32_t bits = 0;
            for (int r = 0; r < regions; r++) bits |= byte(dex + seen + r * size + s / 8);
            n += bits >> (s % 8) & 1;
        }
        return n;
    }
    static constexpr uint32_t DexMagic = 0xBEEFCAFE;

    // How far the story is, from 0 to 100 (the Hall of Fame), for the wheel's lean: the starter, then
    // each of Unova's eight badges, a guess at a first run's hours as Platinum's milestones are.
    static int Progress(int badges, int partyCount, bool cleared)
    {
        static const int byBadges[9] = { 3, 10, 20, 31, 42, 52, 62, 72, 82 };
        if (cleared) return 100;
        if (badges < 0) return -1;
        return badges == 0 && partyCount == 0 ? 0 : byBadges[std::min(badges, 8)];
    }

    // The zones where Fly is allowed, from the ROM's zone headers (a/0/1/2's first file, pokebw2's
    // ZoneHeader, 0x30 bytes a zone: enableFlyFrom the bit 13 of its u16 at +0x1E), for the
    // Teleport malus. False when there are none.
    bool SetZones(const std::vector<uint8_t>& headers)
    {
        FlyFrom.assign(headers.size() / ZoneHeaderSize, 0);
        for (size_t z = 0; z < FlyFrom.size(); z++)
            FlyFrom[z] = (headers[z * ZoneHeaderSize + ZoneFlags + 1] >> 5) & 1; // (bit 13: the high byte's bit 5)
        return !FlyFrom.empty();
    }
    // Where the Teleport malus may come, as the game's own Teleport allows it (hm_event.c): on the
    // field, in a zone the player may fly away from (not a building, a cave, a gate...), with no
    // partner along (FLAG_FOLLOWER, pair_sys.c).
    bool TeleportAllowed() const
    {
        const uint32_t gsys = on ? Read32(GameSystem) : 0;
        if (!InRam(gsys) || !InRam(Read32(gsys + GsysField)) || (Hook >= 0 && !Fw->Ran(Hook, 2))) return false;
        const uint32_t gd = GameData();
        const uint16_t zone = gd ? Read16(gd + GdPlayer + PlayerZone) : 0xFFFF;
        return zone < FlyFrom.size() && FlyFrom[zone] && !(game->follower && Flag(game->follower));
    }
    // Where the save keeps how many of the wheel's revives may still be used (MpGame::ReviveAllowed):
    // a var of the EventWork that no script nor code of Black 2, White 2, Black or White mentions (all
    // their scripts and decompressed code read for it), so it goes with the save, auto-save or not.
    // 0: none found.
    uint32_t RevivesLeft() const
    {
        const uint32_t ew = EventWork();
        return ew ? ew + (RevivesVar - VarFirst) * 2 : 0;
    }

    // The overworld's grid of maps (only while the player is on it, matrix 0): each 32 by 32 tile
    // chunk's zone, 0xFFFF where there is no land (or no zone). False elsewhere.
    bool ReadMatrix(int& w, int& h, std::vector<uint16_t>& cells) const
    {
        const uint32_t gd = GameData();
        const uint32_t mm = gd ? Read32(gd + game->mapMatrix) : 0;
        if (!InRam(mm) || Read32(mm + MatrixId) != 0) return false;
        w = Read16(mm + MatrixWidth);
        h = Read16(mm + MatrixHeight);
        if (w < 1 || h < 1 || w * h > MatrixCells) return false;
        cells.resize((size_t)(w * h));
        for (int i = 0; i < w * h; i++)
            cells[i] = Read32(mm + MatrixChunks + i * 4) == 0xFFFFFFFF ? 0xFFFF : Read16(mm + MatrixZones + i * 2);
        return true;
    }

    // The field's 3D camera (its FieldCamera's G3DCamera, a perspective one: MpGame::ReadCamera's
    // Gen5Camera), or 0 off the field.
    uint32_t CameraAddr() const
    {
        const uint32_t gsys = on ? Read32(GameSystem) : 0;
        const uint32_t field = InRam(gsys) ? Read32(gsys + GsysField) : 0;
        const uint32_t camera = InRam(field) ? Read32(field + FieldCameraSystem) : 0;
        const uint32_t g3d = InRam(camera) ? Read32(camera + CameraG3d) : 0;
        return InRam(g3d) && Read32(g3d) == 0 ? g3d : 0; // (G3DCAM_PROJECTION_PERSPECTIVE)
    }

    static constexpr uint32_t MonSize = 0xDC; // (a PartyPkm)
    // The GameData's PokeParty (capacity, count, then the Pokemon), or 0.
    uint32_t PartyAddr() const
    {
        const uint32_t gd = GameData();
        const uint32_t party = gd ? Read32(gd + GdParty) : 0;
        return InRam(party) ? party : 0;
    }
    // The money (TrainerGameInfoSave's cash, a u32, the badges' bits after it), or 0.
    uint32_t MoneyAddr() const
    {
        const uint32_t gd = GameData();
        return gd ? SaveBlock(Read32(gd + GdSaveControl), TrainerGameInfoBlock) : 0;
    }
    // The Pokedex's species seen (Zukan5: the seen bits from +0x5C, four regions of 0x54 bytes:
    // male, female and their shinies), or -1.
    int DexSeen(uint32_t gd) const
    {
        const uint32_t save = Read32(gd + GdSaveControl);
        const uint32_t sv = InRam(save) ? Read32(save + SaveControlSv) : 0;
        const uint32_t data = InRam(sv) ? Read32(sv + SvData) : 0;
        return InRam(data) ? Seen(*Nds, data + game->dex, 0x5C, 4, 0x54, 649) : -1;
    }
    // The Bag (BagSave: its Items pocket first, the Medicine pocket at BagMedicine), or 0.
    uint32_t BagAddr() const
    {
        const uint32_t gd = GameData();
        const uint32_t bag = gd ? Read32(gd + GdBag) : 0;
        return InRam(bag) ? bag : 0;
    }
    static constexpr uint32_t BagItemsSlots = 310, BagMedicine = 0x7D8, BagMedicineSlots = 48;
    // (Between them, the Key Items' 83 slots at 0x4D8, then the TMs and HMs' 109: the race's TM machine.)
    static constexpr uint32_t BagTms = 0x624, BagTmsSlots = 109;
    // The player's trainer ID, then their secret ID (their PlayerInfo's id), or 0.
    uint32_t TrainerIds() const
    {
        const uint32_t gd = GameData();
        return gd ? Read32(gd + GdPlayer + PlayerInfoId) : 0;
    }
    // Whether the Bag has a Ball to throw (its Items pocket holds them: Poke Ball to Cherish Ball,
    // and the Dream Ball).
    bool HasBalls() const
    {
        const uint32_t bag = BagAddr();
        if (!bag) return false;
        for (uint32_t i = 0; i < BagItemsSlots; i++)
        {
            const uint16_t item = Read16(bag + i * 4), count = Read16(bag + i * 4 + 2);
            if (count && ((item >= 1 && item <= 16) || item == DreamBall)) return true;
        }
        return false;
    }
    // The last wild battle's Pokemon as it was set up (MonSize bytes, a PartyPkm, still encrypted),
    // and its personality; 0 when none was, or it was two at once.
    uint32_t WildPid() const { return WildSeen && !WildDouble ? (uint32_t)Wild[0] | Wild[1] << 8 | Wild[2] << 16 | (uint32_t)Wild[3] << 24 : 0; }
    const std::array<uint8_t, MonSize>& WildMon() const { return Wild; }

private:
    mutable bool PartyLogged = false;
    bool WildSeen = false, WildDouble = false;
    std::array<uint8_t, MonSize> Wild {};

    // BtlSetup_SetWildNormal(setup, gameData, party, status, doubleBattle, heapId): the wild
    // Pokemon's party in r2, two at once or not the fifth argument (the stack's first word). Its
    // first Pokemon copied at once: the party it is given is the encounter's own, soon freed.
    static void EnteredWildSetup(void* user)
    {
        MpGen5* g = static_cast<MpGen5*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        if (g->Nds->IsJITEnabled() && !melonDS::SsrWatch.Between) return; // (the registers as they are only then)
        const uint32_t party = arm.R[2];
        if (!g->InRam(party) || g->Read32(party + 4) == 0) return;
        for (uint32_t i = 0; i < MonSize; i++) g->Wild[i] = g->Read8(party + 8 + i);
        const uint8_t* doubleArg = g->StackWord(arm.R[13]);
        g->WildDouble = doubleArg && doubleArg[0];
        g->WildSeen = true;
    }
    // A word of the stack (the ARM9's data TCM, or main RAM), or null.
    uint8_t* StackWord(uint32_t a) const
    {
        melonDS::ARMv5& arm = Nds->ARM9;
        a &= ~3u;
        if ((a & arm.DTCMMask) == arm.DTCMBase) return arm.DTCM + (a & (melonDS::DTCMPhysicalSize - 1));
        return InRam(a) ? Nds->MainRAM + (a & Nds->MainRAMMask) : nullptr;
    }
    // The GameData (from the GameSystem), or 0.
    uint32_t GameData() const
    {
        const uint32_t gsys = on ? Read32(GameSystem) : 0;
        const uint32_t gd = InRam(gsys) ? Read32(gsys + GsysGameData) : 0;
        return InRam(gd) ? gd : 0;
    }
    // The save's vars and flags (include/save/event_work.h: vars from 0x4000, a u16 each, 431 in
    // Black 2 and 318 in Black, then the flags, a bit each), or 0; and one of its flags.
    uint32_t EventWork() const
    {
        const uint32_t gd = GameData();
        const uint32_t ew = gd ? Read32(gd + GdEventWork) : 0;
        return InRam(ew) ? ew : 0;
    }
    bool Flag(uint16_t flag) const
    {
        const uint32_t ew = EventWork();
        return ew && (Read8(ew + game->flags + flag / 8) >> (flag % 8)) & 1;
    }

    melonDS::NDS* Nds = nullptr;
    FuncWatch* Fw = nullptr;
    uint32_t GameSystem = 0;
    int Hook = -1;
    std::vector<uint8_t> FlyFrom; // each zone's Fly flag (SetZones)
    bool KnowsWild = false;       // BtlSetup_SetWildNormal watched (the Nuzlocke's encounters)

    // GameData's EventWork; the race's revives var (RevivesLeft) and the first var; a ZoneHeader's
    // size and flags. (The same in all four: their own flags' place and partner flag are in Game.)
    static constexpr uint32_t GdEventWork = 0x1AC;
    static constexpr uint16_t RevivesVar = 0x405A, VarFirst = 0x4000;
    static constexpr size_t ZoneHeaderSize = 0x30, ZoneFlags = 0x1E;

    // GameSystem: the GameData and the field (null while it is down).
    static constexpr uint32_t GsysGameData = 0x1C, GsysField = 0x20;
    // Field: its FieldCamera (include/field/field_internal.h); FieldCamera: its G3DCamera
    // (include/field/field_camera.h).
    static constexpr uint32_t FieldCameraSystem = 0x10, CameraG3d = 0x0C;
    // GameData: the SaveControl, the player's own PlayerState (the fifth, 0x44 each, from +4), the
    // Bag, the PokeParty (the MapMatrix and the PlayTime: Game).
    static constexpr uint32_t GdSaveControl = 0x00, GdPlayer = 0x114, GdBag = 0x190, GdParty = 0x194;
    // MapMatrix (include/field/field_map.h): its matrix's ID, width and height, then each chunk's
    // zone (u16) and map (u32, 0xFFFFFFFF for none), 900 of each at most.
    static constexpr uint32_t MatrixId = 0x04, MatrixWidth = 0x08, MatrixHeight = 0x0A, MatrixZones = 0x14, MatrixChunks = 0x71C;
    static constexpr int MatrixCells = 900;
    // PlayerInfo's id in the PlayerState; the Dream Ball's item. (A Bag's slot: an item's id and its
    // count, u16 each: include/save/bag.h.)
    static constexpr uint32_t PlayerInfoId = 0x30, DreamBall = 576;
    // PlayerState: the zone, the position, the 3D facing (DIRECTION_TO_3D_ANGLE), then its
    // PlayerInfo at +0x20 (the sex at its +0x1D), and the extra state (cycling, surfing...).
    static constexpr uint32_t PlayerZone = 0x00, PlayerPos = 0x04, PlayerRotation = 0x18, PlayerGender = 0x3D, PlayerExState = 0x40;
    // SaveControl's SaveData; SaveData's table and data; the table's blocks (12 bytes: id, size,
    // offset); TrainerGameInfoSave's block (SAVE_BLOCK_TRAINER_GAME_INFO).
    static constexpr uint32_t SaveControlSv = 0x10, SvTable = 0x2C, SvData = 0x34, TableBlocks = 0x14, BlockSize = 12,
                              BlockOffset = 8, TrainerGameInfoBlock = 0x34;

    // The save block's address in memory, or 0.
    uint32_t SaveBlock(uint32_t save, uint32_t block) const
    {
        const uint32_t sv = InRam(save) ? Read32(save + SaveControlSv) : 0;
        const uint32_t table = InRam(sv) ? Read32(sv + SvTable) : 0, data = InRam(sv) ? Read32(sv + SvData) : 0;
        const uint32_t blocks = InRam(table) ? Read32(table + TableBlocks) : 0;
        if (!InRam(data) || !InRam(blocks)) return 0;
        const uint32_t at = data + Read32(blocks + block * BlockSize + BlockOffset);
        return InRam(at) ? at : 0;
    }
    // The facing as the race has it (0 up, 1 down, 2 left, 3 right) from the 3D angle, as
    // PlayerState_CalcDirection reads it.
    static int Facing(uint16_t angle)
    {
        if (angle > 0x2000 && angle < 0x6000) return 2;
        if (angle >= 0x6000 && angle <= 0xA000) return 1;
        if (angle > 0xA000 && angle < 0xE000) return 3;
        return 0;
    }

    // (The fifth generation's heaps go past the first 4 MB where the console has more: all of main RAM.)
    bool InRam(uint32_t a) const { return a >= 0x02000000 && a - 0x02000000 <= Nds->MainRAMMask; }
    uint32_t Read32(uint32_t a) const
    {
        uint32_t v;
        memcpy(&v, &Nds->MainRAM[a & Nds->MainRAMMask & ~3u], 4);
        return v;
    }
    uint16_t Read16(uint32_t a) const
    {
        uint16_t v;
        memcpy(&v, &Nds->MainRAM[a & Nds->MainRAMMask & ~1u], 2);
        return v;
    }
    uint8_t Read8(uint32_t a) const { return Nds->MainRAM[a & Nds->MainRAMMask]; }
};
