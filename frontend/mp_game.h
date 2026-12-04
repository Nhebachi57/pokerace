// PokeRace: where each game keeps its player on the overworld, and its camera, so the other
// players can be drawn where they stand.
//
// One table entry per game (Gen4Games), its parts by name. Gen 4 (Diamond, Pearl, Platinum,
// HeartGold, SoulSilver) shares one engine: a FieldSystem holds the location, the camera and the
// player's avatar, whose map object has the tile and the position. Only the way to the
// FieldSystem, the offsets in it and the save's layout differ:
//  - Platinum: the field overlay's FieldSystem_UpdateLocationToPlayerPosition is given it every
//    frame of the overworld (pokeplatinum: src/overlay005/fieldmap.c, FieldMap_Main), so it is
//    taken from the first argument there (r0), with the function table's address.
//  - HeartGold, SoulSilver: the same from ov01_021E5FC0 (pokeheartgold, FieldMap_Main's), with
//    the race's few functions (tools/soulsilver/race_funcs.txt), else from a global pointer,
//    sFieldSysPtr (the navigator in main.cpp reads it too).
// The structures are pokeplatinum's include/field/field_system.h, struct PlayerAvatar
// (src/player_avatar.c), struct MapObject (src/map_object.c) and include/camera.h.
// Gen 5 (Black, White, Black 2, White 2) is a different engine: MpGen5 (mp_gen5.h), which MpGame
// hands the game to when it is not one of these.
#pragma once
#include <algorithm>
#include <bitset>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <random>
#include <string>
#include <utility>
#include <vector>

#include "NDS.h"
#include "basegame.h"
#include "funcwatch.h"
#include "mp_gen5.h"
#include "mp_net.h"

// The camera as the game sets it up (NNS_G3dGlbLookAt and NNS_G3dGlbPerspective), in the world's
// units (16 to a tile): enough to put a point of the world on the top screen as the game does.
struct MpCamera
{
    bool ok = false;
    float eye[3] = {}, target[3] = {}, up[3] = {};
    float cot = 1, aspect = 4.0f / 3; // cos / sin of the half field of view; width / height
    float nearZ = 0, farZ = 0;        // its near and far planes (0: not known)
};

class MpGame
{
    friend class MpRules; // (the random events' rules, on the same wild Pokemon: mp_rules.h)
    friend class MpGive;  // (the streak's legend, from the same free frame as the teleport: mp_give.h)

public:
    bool on = false;
    const char* name = "";

    // `fw` is null for a game that is not watched by its functions (SoulSilver without its
    // race table: then its FieldSystem's global pointer, and no hooks).
    void Init(const char* code, FuncWatch* fw, std::vector<std::string>& names, melonDS::NDS& nds)
    {
        Nds = &nds;
        Fw = fw;
        for (const Gen4& g : Gen4Games())
        {
            if (strcmp(code, g.code)) continue;
            // (Its FieldSystem from the hook's function where its table has it, else from where
            // the game keeps a pointer to it, when that is known.)
            Hook = g.hook && fw ? fw->Find(g.hook) : -1;
            if (Hook >= 0)
            {
                names.push_back(g.hook);
                fw->AddOnEnter(Hook, &MpGame::Entered, this);
            }
            else if (!g.fieldSysPtr)
                return;
            if (g.battleHook && fw && (BattleHook = fw->Find(g.battleHook)) >= 0)
            {
                names.push_back(g.battleHook);
                fw->AddOnEnter(BattleHook, &MpGame::EnteredBattle, this);
            }
            if (g.bagHook && fw && (BagHook = fw->Find(g.bagHook)) >= 0)
            {
                names.push_back(g.bagHook);
                fw->AddOnEnter(BagHook, &MpGame::EnteredBag, this);
            }
            // The Teleport malus: the game's own warp, started from the player's next free frame
            // (EnteredMove) and made Teleport's on its way (EnteredJump: Platinum; EnteredRopeWarp:
            // HeartGold, SoulSilver).
            if (g.mapHeaders && fw && g.moveHook && g.createTask && g.ropeTask && g.ropeLoaded)
            {
                const auto find = [&](const char* name) { return name ? fw->Find(name) : -1; };
                const int move = find(g.moveHook), jump = find(g.jumpHook), ropeWarp = find(g.ropeWarp);
                CreateTask = find(g.createTask);
                RopeTask = find(g.ropeTask);
                RopeInit = find(g.ropeLoaded);
                RopeFadeOut = find(g.ropeFadeOut);
                TeleportWarp = find(g.teleportWarp);
                const bool made = (jump >= 0 && RopeFadeOut >= 0) || (ropeWarp >= 0 && TeleportWarp >= 0);
                CanTeleport = move >= 0 && CreateTask >= 0 && RopeTask >= 0 && RopeInit >= 0 && made;
                if (CanTeleport)
                {
                    names.push_back(g.moveHook);
                    fw->AddOnEnter(move, &MpGame::EnteredMove, this);
                    const bool byJump = jump >= 0 && RopeFadeOut >= 0;
                    names.push_back(byJump ? g.jumpHook : g.ropeWarp);
                    fw->AddOnEnter(byJump ? jump : ropeWarp, byJump ? &MpGame::EnteredJump : &MpGame::EnteredRopeWarp, this);
                }
            }
            // The race's revives: those the game checks, uses in a battle or takes out of the Bag;
            // and the rare encounter's wild Pokemon.
            const std::pair<const char*, void (*)(void*)> items[] = { { g.itemCheckHook, &MpGame::EnteredItemCheck },
                { g.battleItemHook, &MpGame::EnteredBattleItem }, { g.bagRemoveHook, &MpGame::EnteredBagRemove },
                { g.wildRollHook, &MpGame::EnteredWildRoll }, { g.wildMonHook, &MpGame::EnteredWildMon },
                { g.wildDoubleHook, &MpGame::EnteredWildDouble }, { g.healHook, &MpGame::EnteredScriptHeal },
                { g.monInitHook, &MpGame::EnteredMonInit }, { g.heldEffectHook, &MpGame::EnteredHeldEffect },
                { g.itemDataHook, &MpGame::EnteredItemData }, { g.fishHook, &MpGame::EnteredFishing } };
            for (const auto& [item, fn] : items)
                if (item && fw && fw->Find(item) >= 0)
                {
                    names.push_back(item);
                    fw->AddOnEnter(fw->Find(item), fn, this);
                    Fishing |= fn == &MpGame::EnteredFishing;
                }
            G = &g;
            on = true;
            name = g.name;
            fprintf(stderr, "[pokerace] %s: the player and the camera from %s\n", g.name,
                Hook >= 0 ? g.hook : "a global pointer");
            return;
        }
        // (Else a fifth-generation game: MpGen5 reads it, without the table G.)
        Gen5.Init(code, fw, names, nds);
        on = Gen5.on;
        name = Gen5.name;
        // (Its wild Pokemon made, for the rare encounter and the shiny; its script's healing, the
        // Pokemon Center's, for "no healing": the same handler as Gen 4's, the command returning
        // FALSE alike, pokebw2's Scrcmd_Pokemon_PokePartyRecoverAll. Its player's free frames, for
        // the Teleport malus; the battle Bag's question whether the foe hides, for the Nuzlocke's
        // Balls; the game clear, the race's finish; and where it checks, uses and gives up an item,
        // for the race's revives: the party screen's as Gen 4's are, the battle's of its own.)
        // (Black and White have no Funfest mission check; their Pass Power check is the free frame's.)
        const std::pair<const char*, void (*)(void*)> hooks[] = { { "FieldEncount_CreateWildPkm", &MpGame::EnteredGen5Wild },
            { "s0104_PokePartyRecoverAll", &MpGame::EnteredScriptHeal }, { "CheckFunfestMissionEvent", &MpGame::EnteredGen5Idle },
            { "CheckPassPowerDepletedEvent", &MpGame::EnteredGen5Idle }, { "IsPokeBallTargetHiding", &MpGame::EnteredGen5Balls },
            { "EventGameClear_Create", &MpGame::EnteredGen5Clear }, { "StatusRcv_CanUseItem", &MpGame::EnteredItemCheck },
            { "PokeList_SubFromBag", &MpGame::EnteredBagRemove }, { "UseBagItem", &MpGame::EnteredGen5BattleItem },
            { "POKE_TOOL_SetupPartyParamEx", &MpGame::EnteredGen5Setup }, { "ItemEvent_AddItemCore", &MpGame::EnteredGen5HeldItem },
            { "HAND_ITEM_AddFactor", &MpGame::EnteredGen5HeldItem }, // (the held items': Black 2's name, Black's)
            // (A rod out, for the bingo: Black 2's fishing event, every frame; Black's bite.)
            { "EventFieldFishing_Callback", &MpGame::EnteredFishing }, { "FIELD_ENCOUNT_CheckFishingEncount", &MpGame::EnteredFishing } };
        int revives = 0;
        for (const auto& [hook, fn] : hooks)
        {
            const int f = on && fw && !(fn == &MpGame::EnteredGen5Idle && Gen5IdleHook >= 0) ? fw->Find(hook) : -1;
            if (f < 0) continue;
            names.push_back(hook);
            fw->AddOnEnter(f, fn, this);
            if (fn == &MpGame::EnteredGen5Wild) Gen5WildHook = f;
            else if (fn == &MpGame::EnteredScriptHeal) Gen5HealHook = f;
            else if (fn == &MpGame::EnteredGen5Idle) Gen5IdleHook = f;
            else if (fn == &MpGame::EnteredGen5Balls) Gen5BallsHook = f;
            else if (fn == &MpGame::EnteredGen5Setup) Gen5PidHook = f;
            else if (fn == &MpGame::EnteredFishing) Fishing = true;
            else if (fn != &MpGame::EnteredGen5Balls && fn != &MpGame::EnteredGen5Clear && fn != &MpGame::EnteredGen5HeldItem) revives++;
        }
        Gen5Revives = revives == 3; // (all three, or the rule is left to the relay alone)
        TeleportCreate = on && fw ? fw->Find("EventMapChangeTeleport_Create") : -1;
    }

    // A fifth-generation game's zone headers, from its ROM (Multiplayer::Init): the Teleport malus
    // then comes where Fly would be allowed.
    void SetGen5Zones(const std::vector<uint8_t>& headers)
    {
        CanTeleport = Gen5.on && Gen5IdleHook >= 0 && TeleportCreate >= 0 && Gen5.SetZones(headers);
        fprintf(stderr, "[pokerace] %s: the Teleport malus %s\n", name, CanTeleport ? "from the zones' Fly flags" : "not here");
    }

    // The player now; false away from the overworld (a battle, a menu, the title screen).
    bool Read(MpState& s, MpCamera& cam)
    {
        cam.ok = false;
        if (!on) return false;
        if (Gen5.on)
        {
            if (!Gen5.Read(s)) return false;
            ReadCamera(Gen5.CameraAddr(), cam, Gen5Camera);
            s.tp = CanTeleport ? TeleportAllowed() : -1;
            if (s.progress >= 0 && s.progress != LastProgress)
            {
                fprintf(stderr, "[pokerace] story: %d%% (%d badges)\n", s.progress, s.badges);
                LastProgress = s.progress;
            }
            return true;
        }
        const uint32_t fs = Fs();
        // (The hook runs every frame of the overworld: if it has not, the overworld is not up.)
        const bool field = Hook >= 0 ? Fw->Ran(Hook, 2) : true;
        if (!InRam(fs) || !field) return false;
        const uint32_t loc = Read32(fs + G->location), avatar = Read32(fs + G->avatar);
        const uint32_t obj = InRam(avatar) ? Read32(avatar + AvatarMapObject) : 0;
        if (!InRam(loc) || !InRam(obj)) return false;
        // (Tiles kept to the relay's range: a frame of a map object being freed during a warp
        // could otherwise have it refuse the state and drop the link.)
        auto tile = [&](uint32_t a) { return std::clamp((int)Read32(a), -32768, 32767); };
        s.map = (int)(Read32(loc) & 0xFFFF);
        s.x = tile(obj + ObjX);
        s.y = tile(obj + ObjY);
        s.z = tile(obj + ObjZ);
        s.fx = (int32_t)Read32(obj + ObjPos);
        s.fy = (int32_t)Read32(obj + ObjPos + 4);
        s.fz = (int32_t)Read32(obj + ObjPos + 8);
        s.dir = (int)(Read32(obj + ObjFacing) & 3);
        s.gender = G->avatarGender ? (int)(Read32(avatar + G->avatarGender) & 1) : 0;
        s.mode = G->avatarState ? (int)(Read32(avatar + G->avatarState) & 15) : 0;
        s.field = 1;
        const uint32_t mm = G->mapMatrix ? Read32(fs + G->mapMatrix) : 0;
        s.mx = InRam(mm) ? (int)Nds->MainRAM[(mm + MatrixId) & Nds->MainRAMMask] : -1;
        // The badges won, for the wheel's prizes (the TrainerInfo block of the save data holds
        // name, id, money, gender, language, then a bit for each badge: pokeplatinum's
        // include/trainer_info.h; HeartGold and SoulSilver have Kanto's in a byte of their own).
        const uint32_t sd = G->badges ? SaveData() : 0;
        const auto count = [&](uint32_t at) { return at ? (int)std::bitset<8>(Nds->MainRAM[(sd + at) & Nds->MainRAMMask]).count() : 0; };
        s.badges = sd ? count(G->badges) + count(G->badges2) : -1;
        // (And the money, for the duels' stakes: the poorer duellist's is the most at stake.)
        s.money = sd && G->money ? (int)std::min<uint32_t>(Read32(sd + G->money), 999999) : -1;
        // (And the play time, in seconds: the relay compares it with the time the race let them
        // play, to see play outside it, or an older save loaded again.)
        if (sd && G->playTime)
        {
            const uint32_t pt = sd + G->playTime;
            const auto byte = [&](uint32_t a) { return std::min((int)Nds->MainRAM[a & Nds->MainRAMMask], 59); };
            s.playtime = std::min((int)Read16(pt), 999) * 3600 + byte(pt + 2) * 60 + byte(pt + 3); // (the game stops at 999:59)
        }
        // (And the race's finish line: the Hall of Fame entered, TrainerInfo's isMainStoryCleared,
        // three bytes after the badges, which the game sets as the Hall of Fame starts; or the
        // var a game sets there, HeartGold and SoulSilver's for Red beaten on Mt. Silver.)
        if (sd && G->finishVar)
            s.league = Read16(VarsFlags(sd) + (G->finishVar - VarFirst) * 2) == 1;
        else
            s.league = sd && G->badges ? Nds->MainRAM[(sd + G->badges + 3) & Nds->MainRAMMask] & 1 : -1;
        // (And whether the Teleport malus may come here: the relay leaves it out elsewhere.)
        s.tp = CanTeleport ? TeleportAllowed() : -1;
        // (And how far the story is, for the wheel's lean: Progress.)
        s.progress = sd && G->story ? Progress(sd, s.badges, s.league) : -1;
        s.dex = sd && G->dex ? MpGen5::Seen(*Nds, sd + G->dex, 0x44, 1, 0x40, 493) : -1; // (the bingo's "new species seen")
        if (s.progress >= 0 && s.progress != LastProgress)
        {
            fprintf(stderr, "[pokerace] story: %d%% (the save's flags at +0x%X)\n", s.progress, VarsFlags(sd) + G->varsFlagsFlags - sd);
            LastProgress = s.progress;
        }
        if (G->camera) ReadCamera(Read32(fs + G->camera), cam);
        return true;
    }

    // The outdoors' grid of maps (only while the player is outdoors, matrix 0): each 32 by 32
    // tile chunk's map header, 0xFFFF where there is no land. False elsewhere.
    bool ReadMatrix(int& w, int& h, std::vector<uint16_t>& cells)
    {
        if (on && Gen5.on) return Gen5.ReadMatrix(w, h, cells);
        if (!on || !G || !G->mapMatrix) return false;
        const uint32_t fs = Fs();
        if (!InRam(fs)) return false;
        const uint32_t mm = Read32(fs + G->mapMatrix);
        if (!InRam(mm) || Nds->MainRAM[(mm + MatrixId) & Nds->MainRAMMask] != 0) return false;
        w = Nds->MainRAM[mm & Nds->MainRAMMask];
        h = Nds->MainRAM[(mm + 1) & Nds->MainRAMMask];
        if (w < 1 || h < 1 || w * h > G->matrixCells) return false;
        cells.resize((size_t)(w * h));
        for (int i = 0; i < w * h; i++)
            cells[i] = Read16(mm + G->matrixLand + i * 2) == 0xFFFF ? 0xFFFF : Read16(mm + MatrixHeaders + i * 2);
        return true;
    }

    // The party to show (a Party: its count at +4, its Pokemon from +8): in a battle the battle's own
    // copy, which it keeps up to date at each hit (BtlCmd_UpdateHealthBarValue); elsewhere the save
    // data's, which the battle only writes back at its end.
    uint32_t PartyAddr() const
    {
        if (Gen5.on) return Gen5.PartyAddr(); // (the GameData's: the battle writes it back at its end)
        if (const uint32_t b = Battle())
        {
            const uint32_t p = Read32(b + G->battleParties);
            if (InRam(p)) return p;
        }
        const uint32_t sd = SaveData();
        return sd ? sd + G->party : 0;
    }

    // The game's save data in memory (SaveData, where the money, the bag and the party live), or 0.
    uint32_t SaveData() const
    {
        if (!on || !G || !G->saveData) return 0;
        const uint32_t fs = Fs();
        if (!InRam(fs)) return 0;
        const uint32_t sd = Read32(fs + G->saveData);
        return InRam(sd) ? sd : 0;
    }

    uint32_t Read32(uint32_t a) const
    {
        uint32_t v = 0;
        if (const uint8_t* p = Ptr(a, 4)) memcpy(&v, p, 4);
        return v;
    }
    uint16_t Read16(uint32_t a) const
    {
        uint16_t v = 0;
        if (const uint8_t* p = Ptr(a, 2)) memcpy(&v, p, 2);
        return v;
    }
    void Write32(uint32_t a, uint32_t v)
    {
        if (uint8_t* p = Ptr(a, 4)) memcpy(p, &v, 4);
    }
    void Write16(uint32_t a, uint16_t v)
    {
        if (uint8_t* p = Ptr(a, 2)) memcpy(p, &v, 2);
    }

    // A point of the world (the game's fixed point) on the top screen, in its pixels (0-256 across
    // the DS's own screen, beyond it in the wide view); false when it is behind the camera.
    // `dist`: how far in front of the camera it is (along its view, in the world's units).
    static bool Project(const MpCamera& c, int32_t fx, int32_t fy, int32_t fz, float& sx, float& sy, float* dist = nullptr)
    {
        const float p[3] = { fx / 4096.0f, fy / 4096.0f, fz / 4096.0f };
        float f[3] = { c.target[0] - c.eye[0], c.target[1] - c.eye[1], c.target[2] - c.eye[2] };
        Normalise(f);
        float s[3];
        Cross(f, c.up, s);
        Normalise(s);
        float u[3];
        Cross(s, f, u);
        const float v[3] = { p[0] - c.eye[0], p[1] - c.eye[1], p[2] - c.eye[2] };
        const float depth = Dot(v, f);
        if (depth < 1.0f) return false;
        const float nx = c.cot / c.aspect * Dot(v, s) / depth, ny = c.cot * Dot(v, u) / depth;
        sx = (nx + 1) * 128;
        sy = (1 - ny) * 96;
        if (dist) *dist = depth;
        return true;
    }

    // Black, White, Black 2, White 2: the move of each TM, TM01 to TM95, as this ROM holds them (a
    // randomized ROM has its own): the main code's table after the halfwords 0x0387, 0x0388, with
    // TM01-92, the 6 HMs, then TM93-95 (as the Universal Pokemon Randomizer finds and writes it,
    // Gen5RomHandler.getTMMoves). Platinum (after 0xD1 to 0xD4, at 0x020F0BFC), HeartGold and
    // SoulSilver (after 0x1E, 0x32, at 0x021000CC): TM01 to TM92, then the 8 HMs, left out, their
    // first four Cut, Fly, Surf and Strength in every ROM (the randomizer never changes them: a check
    // that it is the table). For the race's TM machine (pokerace/tms.py).
    bool ReadTmMoves(std::vector<uint16_t>& moves) const
    {
        moves.clear();
        if (!on || (!Gen5.on && !(G && G->tms.slots))) return false;
        static constexpr uint32_t Start = 0x02000000;
        static const std::vector<uint16_t> Pt = { 0xD1, 0xD2, 0xD3, 0xD4 }, Hgss = { 0x1E, 0x32 }, Fifth = { 0x0387, 0x0388 };
        static constexpr uint16_t Hms[4] = { 15, 19, 57, 70 };
        const uint32_t End = Gen5.on ? 0x02100000 : 0x02140000, count = Gen5.on ? 101 : 92, maxMove = Gen5.on ? 559 : 467;
        for (const auto* pre : Gen5.on ? std::vector<const std::vector<uint16_t>*>{ &Fifth } : std::vector<const std::vector<uint16_t>*>{ &Pt, &Hgss })
        {
            const uint32_t after = (uint32_t)pre->size() * 2;
            for (uint32_t a = Start; a + after + (count + 4) * 2 <= End; a += 2)
            {
                bool at = true;
                for (size_t i = 0; i < pre->size() && at; i++) at = Read16(a + (uint32_t)i * 2) == (*pre)[i];
                for (uint32_t i = 0; i < 4 && at && !Gen5.on; i++) at = Read16(a + after + (count + i) * 2) == Hms[i];
                if (!at) continue;
                std::vector<uint16_t> found;
                for (uint32_t i = 0; i < count; i++)
                    if (!Gen5.on || i < 92 || i >= 98) found.push_back(Read16(a + after + i * 2));
                bool good = true;
                for (uint16_t m : found) good = good && m >= 1 && m <= maxMove;
                if (!good) continue;
                moves = found;
                return true;
            }
        }
        return false;
    }

private:
    struct Milestone
    {
        uint16_t flag;   // the flag the game sets (0: a number of badges)
        uint8_t badges;  // the badges, without a flag
        uint8_t percent; // how far along the story it is
    };
    struct Pocket
    {
        uint32_t offset = 0; // SaveData: the pocket's first slot (a u16 item, a u16 count each)
        uint32_t slots = 0;
    };
    struct Gen4
    {
        const char* code = nullptr;
        const char* name = nullptr;
        const char* hook = nullptr;  // a function given the FieldSystem in r0 every overworld frame, or
        uint32_t fieldSysPtr = 0;    // where a pointer to it is kept (0: not known)
        uint32_t location = 0;       // FieldSystem: Location* (its first word the map header)
        uint32_t camera = 0;         // FieldSystem: Camera* (0: not known yet: the others not drawn)
        uint32_t avatar = 0;         // FieldSystem: PlayerAvatar*
        uint32_t avatarGender = 0;   // PlayerAvatar: gender (0: not known yet)
        uint32_t avatarState = 0;    // PlayerAvatar: walking, cycling, surfing... (0: not known yet)
        uint32_t saveData = 0;       // FieldSystem: SaveData* (0: not known yet; no effects on the data)
        uint32_t mapMatrix = 0;      // FieldSystem: MapMatrix* (0: not known yet; no map, no event tiles)
        uint32_t matrixLand = 0;     // MapMatrix: its land data (after the headers and the heights)
        int matrixCells = 0;         // MapMatrix: the most maps its grid holds
        // SaveData: where its body starts, where its table of blocks has the offset of each (16
        // bytes a block), and the flags after the vars in the vars and flags' block.
        uint32_t saveBody = 0, savePages = 0, varsFlagsFlags = 0;
        uint32_t badges = 0;         // SaveData: TrainerInfo's badgeMask, a bit a badge (0: not known yet)
        uint32_t badges2 = 0;        // SaveData: a second region's badges (HeartGold, SoulSilver: Kanto's), or 0
        uint32_t money = 0;          // SaveData: TrainerInfo's money, a u32 (0: not known yet)
        uint32_t playTime = 0;       // SaveData: PlayerSave's PlayTime, hours (u16), minutes, seconds (0: not known yet)
        uint32_t trainerIds = 0;     // SaveData: TrainerInfo's id, the trainer ID then the secret ID
        uint32_t party = 0;          // SaveData: the Party (its count at +4, its Pokemon from +8)
        uint32_t dex = 0;            // SaveData: the Pokedex (PKHeX's Zukan4: its seen bits at +0x44; 0: not known)
        const char* fishHook = nullptr; // a function run every frame a rod is out (none: no fishing for the bingo)
        uint16_t finishVar = 0;     // the var set to 1 at the race's finish (0: the Hall of Fame's bit, Read)
        Pocket balls, medicine, items, tms; // the Bag's pockets the effects use (mp_effects.h, Pocket)
        uint16_t revivesVar = 0;     // a var the game leaves unused, for the wheel's revives left (0: no revive rule)
        const char* battleHook = nullptr; // a function given the BattleSystem in r0 every frame of a battle, or none
        uint32_t battleIn = 0;       // or given what holds it: the BattleSystem's offset in that (0: given it)
        uint32_t battleParties = 0;  // BattleSystem: Party* parties[], the player's first
        const char* bagHook = nullptr; // a function given the battle Bag's context in r0 as it opens, or none
        uint32_t mapHeaders = 0;     // sMapHeaders, 24 bytes a map, its flags a u32 at +0x14 (0: no Teleport malus)
        uint32_t mapHeaderCount = 0; // its maps
        uint32_t flyMask = 0;        // the flags' isFlyAllowed (Teleport goes where Fly would)
        uint16_t partnerFlag = 0;    // the flag of a partner along (no Teleport then)
        uint32_t avatarMoveState = 0; // PlayerAvatar: playerMoveState (none or a step's end: between two steps)
        // The Teleport malus's functions: the player's own move on a free frame (PlayerAvatar in r0),
        // FieldSystem_CreateTask, a task that starts the Escape Rope's warp by itself, and a function
        // of the overlay that warp needs (loaded when it is). Made Teleport's: Platinum, as its task
        // jumps to ropeFadeOut (jumpHook: the task, the function, its env in r0-r2); HeartGold and
        // SoulSilver, its warp step (ropeWarp) sent on to Teleport's own (teleportWarp).
        const char* moveHook = nullptr;
        const char* createTask = nullptr;
        const char* ropeTask = nullptr;
        const char* ropeLoaded = nullptr;
        const char* jumpHook = nullptr;
        const char* ropeFadeOut = nullptr;
        const char* ropeWarp = nullptr;
        const char* teleportWarp = nullptr;
        const char* itemCheckHook = nullptr;  // a Pokemon's item checked, the item in r1 (none: no revive rule)
        const char* battleItemHook = nullptr; // an item used in a battle, the item its fifth argument (on the stack)
        const char* bagRemoveHook = nullptr;  // an item taken out of the Bag, the item in r1
        const char* heldEffectHook = nullptr; // a battler's held item's effect asked (BattleContext, battler)
        const char* itemDataHook = nullptr;   // an item's data asked in a battle (BattleContext, item, param)
        const std::vector<Milestone>* story = nullptr; // the story's milestones (none: no progress)
        const char* wildRollHook = nullptr;   // a random wild encounter rolled (none: no rare encounter)
        const char* wildMonHook = nullptr;    // a wild Pokemon made, its species in r0
        const char* wildDoubleHook = nullptr; // two wild Pokemon rolled at once (no catch in such a battle)
        const char* healHook = nullptr;       // a script's healing of the party (the nurse's), returning FALSE in r0
        const char* monInitHook = nullptr;    // a Pokemon made: its personality chosen ([sp]) and given ([sp+4])
        // The overworld characters' archive in the ROM and the player's own in it, a boy and a girl
        // (mp_sprites.h), so the others are drawn as the game draws its trainers; none: figures.
        const char* sprites = nullptr;
        const char* spriteBoy = nullptr;
        const char* spriteGirl = nullptr;
        const char* spriteRides[2][2] = {};  // the same on a bike, then surfing: boy, girl (none: walking frames)
        const char* battleSprites = nullptr; // the Pokemon's battle sprites' archive (mp_parade.h; none: no invasion)
    };

    // Platinum (US; pokeplatinum).
    static Gen4 Platinum()
    {
        Gen4 g;
        g.code = "CPUE";
        g.name = "Platinum";
        g.hook = "FieldSystem_UpdateLocationToPlayerPosition";
        g.location = 0x1C;
        g.camera = 0x24;
        g.avatar = 0x3C;
        g.avatarGender = 0x20;
        g.avatarState = 0x1C;
        g.saveData = 0x0C;
        g.mapMatrix = 0x2C;
        g.matrixLand = 0xA92;
        g.matrixCells = 900;
        g.saveBody = 0x14;
        g.savePages = 0x2002C;
        g.varsFlagsFlags = 0x240;
        g.badges = 0x96;
        g.money = 0x90;
        g.playTime = 0x9E;
        g.trainerIds = 0x8C;
        g.party = 0xAC;
        g.dex = 0x133C; // (the save file's 0x1328)
        g.fishHook = "FieldTask_Fishing";
        g.balls = { 0xD00, 15 };
        g.medicine = { 0xB60, 40 };
        g.items = { 0x644, 165 };
        g.tms = { 0x9A0, 100 }; // (TMs and HMs: after the 165 items and 50 key items, before the 12 mails)
        g.revivesVar = 0x411C; // (VAR_UNUSED_0x411C)
        g.battleHook = "BattleSystem_ExecuteBattlerCommand";
        g.battleParties = 0x68;
        g.bagHook = "BattleBagTask_Start";
        g.mapHeaders = 0x020E601C; // (the table MapHeader_IsFlyAllowed reads, its literal)
        g.mapHeaderCount = 593;
        g.flyMask = 0x80000000;     // (its u16 at +0x16, the top bit)
        g.partnerFlag = 0x961;      // (FLAG_HAS_PARTNER)
        g.avatarMoveState = 0x18;
        g.moveHook = "PlayerAvatar_MoveMain";
        g.createTask = "FieldSystem_CreateTask";
        g.ropeTask = "WarpWithEscapeRope";
        g.ropeLoaded = "FieldWarp_InitEscapeRope";
        g.jumpHook = "FieldTask_InitJump";
        g.ropeFadeOut = "FieldWarp_EscapeRopeFadeOut";
        g.itemCheckHook = "Pokemon_CheckItemEffects";
        g.battleItemHook = "BattleSystem_UseBagItem";
        g.bagRemoveHook = "Bag_TryRemoveItem";
        g.heldEffectHook = "Battler_HeldItemEffect";
        g.itemDataHook = "BattleSystem_GetItemData";
        g.story = &PlatinumStory();
        g.wildRollHook = "TryGenerateWildMon";
        g.wildMonHook = "CreateWildMon";
        g.wildDoubleHook = "TryGenerateGrassEncounter_DoubleBattle";
        g.healHook = "ScrCmd_HealParty";
        g.monInitHook = "Pokemon_InitWith";
        g.sprites = "data/mmodel/mmodel.narc";
        g.spriteBoy = "pl_boy01c";   // (Lucas and Dawn in their Platinum clothes)
        g.spriteGirl = "pl_girl01c";
        g.spriteRides[0][0] = "pl_cyclehero", g.spriteRides[0][1] = "pl_cycheroine";
        g.spriteRides[1][0] = "pl_swimhiro", g.spriteRides[1][1] = "pl_swimhiroine";
        g.battleSprites = "poketool/pokegra/pl_pokegra.narc";
        return g;
    }

    // HeartGold and SoulSilver (US; pokeheartgold): the same in main RAM and in the overlays the
    // race uses (they differ in three others). The save as PKHeX's SAV4HGSS has it, 0x10 further
    // in RAM; its blocks' table (SaveData's arrayHeaders, their offsets). No double wild battles in
    // these games.
    static Gen4 HeartGoldSoulSilver(const char* code, const char* name)
    {
        Gen4 g;
        g.code = code;
        g.name = name;
        g.hook = "ov01_021E5FC0";
        g.fieldSysPtr = 0x021D4158;
        g.location = 0x20;
        g.camera = 0x24;
        g.avatar = 0x40;
        g.avatarGender = 0x1C;
        g.avatarState = 0x18;
        g.saveData = 0x0C;
        g.mapMatrix = 0x30;
        g.matrixLand = 0x964;
        g.matrixCells = 799;
        g.saveBody = 0x10;
        g.savePages = 0x2301C;
        g.varsFlagsFlags = 0x2E0;
        g.badges = 0x8E;
        g.badges2 = 0x93;
        g.money = 0x88;
        g.playTime = 0x96;
        g.trainerIds = 0x84;
        g.party = 0xA0;
        g.dex = 0x12C8; // (the save file's 0x12B8)
        g.fishHook = "Task_OverworldFish"; // (field_use_item.c: the rods' task; tools/soulsilver/race_funcs.txt)
        g.finishVar = 0x40FD; // (set by Red's script on Mt. Silver's summit, scr_seq_0107_D41R0108)
        g.balls = { 0xD14, 24 };
        g.medicine = { 0xB74, 40 };
        g.items = { 0x654, 165 };
        g.tms = { 0x9B0, 101 }; // (TMs and HMs: after the 165 items and 50 key items, before the 12 mails)
        // (A var no script nor code of the game uses, in a block of them never cleared: only the
        // temporary vars 0x4000 to 0x401F are, script_manager.c.)
        g.revivesVar = 0x4060;
        g.battleHook = "ov12_02238358"; // (its OverlayManager in r0: the BattleSystem its data)
        g.battleIn = 0x1C;
        g.battleParties = 0x68;
        g.bagHook = "ov08_022225D4";
        // (sMapHeaders: 540 maps, isFlyAllowed the bit 28 of their flags; FLAG_HAVE_FOLLOWER.)
        g.mapHeaders = 0x020F6BE0;
        g.mapHeaderCount = 540;
        g.flyMask = 1u << 28;
        g.partnerFlag = 0x961;
        g.avatarMoveState = 0x14;
        g.moveHook = "PlayerAvatar_MoveControl"; // (FieldSystem_Control's, field_system.c)
        g.createTask = "FieldSystem_CreateTask";
        g.ropeTask = "Task_JumpToFieldEscapeRope"; // (field_use_item.c: the Escape Rope's task and env)
        g.ropeLoaded = "Task_FieldEscapeRope";
        g.ropeWarp = "ov02_0224C1B8";     // (the rope's warp step: the dungeon's door)
        g.teleportWarp = "ov02_0224C840"; // (Teleport's: the last Pokemon Center's, from the black-out spawn)
        // (The party screen asks CanUseItemOnMonInParty, which asks this; the battle's party
        // screen and its script apply an item with BattleSystem_RecoverStatus, its fifth
        // argument on the stack; the Bag gives it up with Bag_TakeItem.)
        g.itemCheckHook = "CanUseItemOnPokemon";
        g.battleItemHook = "BattleSystem_RecoverStatus";
        g.bagRemoveHook = "Bag_TakeItem";
        g.heldEffectHook = "GetBattlerHeldItemEffect"; // (tools/soulsilver/race_funcs.txt, by their shape)
        g.itemDataHook = "GetItemVar";
        g.story = &HgssStory();
        g.wildRollHook = "FieldSystem_GenerateRegularEncounter";
        g.wildMonHook = "GenerateWildNonShinyAndAddToParty";
        g.healHook = "ScrCmd_HealParty";
        g.monInitHook = "CreateMon";
        g.sprites = "a/0/8/1";
        g.spriteBoy = "hero";        // (Ethan and Lyra)
        g.spriteGirl = "heroine";
        g.spriteRides[0][0] = "cyclehero", g.spriteRides[0][1] = "cycleheroine";
        g.spriteRides[1][0] = "swimhero", g.spriteRides[1][1] = "swimheroine";
        g.battleSprites = "a/0/0/4";
        return g;
    }

    static const std::vector<Gen4>& Gen4Games()
    {
        static const std::vector<Gen4> games = { Platinum(), HeartGoldSoulSilver("IPGE", "SoulSilver"),
                                                 HeartGoldSoulSilver("IPKE", "HeartGold") };
        return games;
    }
    // HeartGold and SoulSilver's story to Red, in the order it is played (the flags pokeheartgold's
    // scripts set, the badges counted, Johto's then Kanto's): the finish is Red beaten (finishVar).
    static const std::vector<Milestone>& HgssStory()
    {
        static const std::vector<Milestone> story = {
            { 0x6A, 0, 3 },   // the starter, from Professor Elm
            { 0x6B, 0, 5 },   // the Pokedex, from Professor Oak
            { 0, 1, 9 },      // Zephyr Badge (Violet City)
            { 0x7B, 0, 12 },  // Team Rocket out of the Slowpoke Well (Azalea Town)
            { 0, 2, 16 },     // Hive Badge
            { 0, 3, 21 },     // Plain Badge (Goldenrod City)
            { 0, 4, 26 },     // Fog Badge (Ecruteak City)
            { 0, 5, 30 },     // Storm Badge or Mineral Badge
            { 0, 6, 34 },
            { 0xCA, 0, 38 },  // Team Rocket's hideout cleared (Mahogany Town)
            { 0, 7, 42 },     // Glacier Badge
            { 0xC6, 0, 46 },  // the Radio Tower freed (Goldenrod City)
            { 0, 8, 50 },     // Rising Badge (Blackthorn City)
            { 0x964, 0, 58 }, // the Elite Four beaten (FLAG_GAME_CLEAR)
            { 0xF2, 0, 61 },  // the S.S. Ticket, to Kanto
            { 0, 9, 65 },     // Kanto's badges, one by one
            { 0, 10, 68 },
            { 0, 11, 71 },
            { 0, 12, 74 },
            { 0, 13, 77 },
            { 0, 14, 80 },
            { 0, 15, 84 },
            { 0, 16, 90 },
            { 0x12B, 0, 95 }, // Mt. Silver opened by Professor Oak
        };
        return story;
    }

    // Platinum's story to the Hall of Fame, in the order it is played: a flag the game sets once
    // and keeps (pokeplatinum: generated/vars_flags.txt; a first arrival is a town's Fly spot) or a
    // number of badges, each with how far along it is (a guess at a first run's hours).
    static const std::vector<Milestone>& PlatinumStory()
    {
        static const std::vector<Milestone> story = {
            { 0x090, 0, 2 },  { 0x9B7, 0, 4 },  { 0x0F3, 0, 5 },  { 0x9B9, 0, 7 },  // Pokedex, Jubilife, Poketch, Oreburgh
            { 0, 1, 10 },     { 0x9B2, 0, 12 }, { 0x9C4, 0, 14 }, { 0x9BA, 0, 16 }, // Roark, Floaroma, Eterna Forest, Eterna
            { 0, 2, 20 },     { 0x081, 0, 22 }, { 0x082, 0, 23 }, { 0x9BB, 0, 26 }, // Gardenia, Galactic Eterna Building, Bicycle, Hearthome
            { 0, 3, 30 },     { 0x9B3, 0, 32 }, { 0x9BD, 0, 35 }, { 0, 4, 39 },     // Fantina, Solaceon, Veilstone, Maylene
            { 0x9BC, 0, 41 }, { 0, 5, 45 },     { 0x9B4, 0, 48 }, { 0x9B8, 0, 52 }, // Pastoria, Wake, Celestic, Canalave
            { 0, 6, 56 },     { 0x0A8, 0, 58 }, { 0x13E, 0, 60 }, { 0x0BA, 0, 62 }, // Byron, Lake Valor, Saturn at Valor Cavern, Lake Verity
            { 0x9BF, 0, 65 }, { 0, 7, 69 },     { 0x9DD, 0, 71 }, { 0x0AD, 0, 73 }, // Snowpoint, Candice, Galactic HQ, Saturn at the HQ
            { 0x9C7, 0, 76 }, { 0x9AD, 0, 79 }, { 0x9BE, 0, 82 }, { 0, 8, 86 },     // Spear Pillar, Distortion World, Sunyshore, Volkner
            { 0x9C0, 0, 88 }, { 0x9F4, 0, 92 }, { 0x0B0, 0, 94 }, { 0x0B1, 0, 95 }, // Victory Road, the League, Aaron, Bertha
            { 0x0B2, 0, 97 }, { 0x0B3, 0, 98 }, { 0x0B4, 0, 99 },                   // Flint, Lucian, Cynthia
        };
        return story;
    }
    // MapMatrix (pokeplatinum: include/map_matrix.h): width, height and its ID in its first bytes,
    // then the map header of each chunk and, further on, its land data (0xFFFF: none: the game's
    // matrixLand, after as many heights as its grid's most maps).
    static constexpr uint32_t MatrixId = 0x02, MatrixHeaders = 0x06;
    static constexpr uint32_t VarFirst = 0x4000; // the first var's number (the vars and flags: VarsFlags)

    uint32_t Fs() const { return Hook >= 0 ? FieldSys : G ? Read32(G->fieldSysPtr) : 0; } // (0: a Gen 5 game, MpGen5's)
    // The same in every Gen 4 game: PlayerAvatar's map object, and MapObject's facing, tile and
    // position (VecFx32, the tile's centre while standing, in between while walking).
    static constexpr uint32_t AvatarMapObject = 0x30;
    static constexpr uint32_t ObjFacing = 0x28, ObjX = 0x64, ObjY = 0x68, ObjZ = 0x6C, ObjPos = 0x70;
    // Where a camera keeps its perspective projection (the sine and cosine of half its field of
    // view, its aspect) and its look-at (eye, target, up), each fx32. Gen 4's Camera:
    // CameraPerspectiveProjection, then CameraLookAt (position, target, up). Gen 5's G3DCamera
    // (pokebw2: src/gfl/g3d_camera.c): the projection's type first, and the look-at's up before
    // its target. The near and far planes: Gen 4's after the aspect (SoulSilver's 150 and 1200),
    // Gen 5's a word further (White's 1 and 1024, read in a game).
    struct CamLayout { uint32_t sin, cos, aspect, eye, target, up, nearZ, farZ; };
    static constexpr CamLayout Gen4Camera { 0x00, 0x04, 0x08, 0x14, 0x20, 0x2C, 0x0C, 0x10 };
    static constexpr CamLayout Gen5Camera { 0x04, 0x08, 0x0C, 0x20, 0x38, 0x2C, 0x14, 0x18 };

    void ReadCamera(uint32_t cam, MpCamera& c, const CamLayout& at = Gen4Camera)
    {
        if (!InRam(cam)) return;
        const int32_t sn = (int32_t)Read32(cam + at.sin), cs = (int32_t)Read32(cam + at.cos);
        const int32_t aspect = (int32_t)Read32(cam + at.aspect);
        if (sn <= 0 || cs <= 0 || aspect <= 0) return;
        for (int i = 0; i < 3; i++)
        {
            c.eye[i] = (int32_t)Read32(cam + at.eye + i * 4) / 4096.0f;
            c.target[i] = (int32_t)Read32(cam + at.target + i * 4) / 4096.0f;
            c.up[i] = (int32_t)Read32(cam + at.up + i * 4) / 4096.0f;
        }
        c.cot = (float)cs / sn;
        c.aspect = aspect / 4096.0f;
        c.nearZ = (int32_t)Read32(cam + at.nearZ) / 4096.0f;
        c.farZ = (int32_t)Read32(cam + at.farZ) / 4096.0f;
        if (c.nearZ <= 0 || c.farZ <= c.nearZ) c.nearZ = c.farZ = 0;
        const float f[3] = { c.target[0] - c.eye[0], c.target[1] - c.eye[1], c.target[2] - c.eye[2] };
        c.ok = Dot(f, f) > 1.0f && Dot(c.up, c.up) > 0.01f;
    }

    static void Entered(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        g->FieldSys = g->Nds->ARM9.R[0];
    }
    static void EnteredBattle(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        // (Given the BattleSystem, or what holds it: HeartGold's OverlayManager, its data.)
        const uint32_t r0 = g->Nds->ARM9.R[0];
        g->BattleSys = g->G->battleIn ? g->Read32(r0 + g->G->battleIn) : r0;
    }
    // The battle's Bag opening (BattleBagTask_Start: its BattleBagContext in r0, filled by then,
    // battle_display.c). Against a Pokemon the Nuzlocke forbids catching (the relay said so:
    // NoCatchPid), the Bag is told it is out of sight (opponentHidden): it then refuses the Balls
    // with its own words and keeps them (battle_bag.c, TryUseItem).
    // (The random event "Captures interdites", NoBalls: against every Pokemon, the same way.)
    static void EnteredBag(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        const uint32_t ctx = g->Nds->ARM9.R[0];
        const uint32_t pid = g->NoCatchPid.load();
        const bool banned = g->NoBalls;
        if (!g->InRam(ctx) || (!banned && (!pid || g->EnemyPid() != pid))) return;
        g->Nds->MainRAM[(ctx + BagOpponentHidden) & g->Nds->MainRAMMask] = 1;
        (banned ? g->BallsBanned : g->BagRefused) = true;
        fprintf(stderr, "[pokerace] %s: the Balls refused against %08X\n", banned ? "random event" : "Nuzlocke", g->EnemyPid());
    }

    // The race's revives (BlockRevives): only those the wheel gave may be used, as many as the save
    // keeps in RevivesLeft. One the race does not allow becomes no item at all as the game checks
    // it, so the game says it would have no effect and keeps it: on the party screen
    // (Pokemon_CheckItemEffects, the item in r1, item_use_pokemon.c) and in a battle
    // (BattleSystem_UseBagItem, the item its fifth argument, on the stack, battle_system.c). One
    // allowed counts as used once it leaves the Bag soon after (Bag_TryRemoveItem, r1): one sold or
    // thrown away does not.
    bool ReviveAllowed(uint32_t item)
    {
        if (!BlockRevives || !IsRevive(item)) return true;
        const uint32_t left = RevivesLeft();
        if (left && Read16(left))
        {
            ReviveArmed = Fw->CurrentFrame();
            return true;
        }
        ReviveRefused = true;
        fprintf(stderr, "[pokerace] revive %u refused: not one of the wheel's\n", item);
        return false;
    }
    // The random event "Pharmacie fermee" (NoHealItems): in a battle (EnteredBattleItem,
    // EnteredGen5BattleItem), every healing item of the Bag, berries and revives too, refused the
    // same way; else the race's revives' rule. Out of one, the Bag heals as ever.
    bool ItemAllowed(uint32_t item)
    {
        if (!NoHealItems || !IsHealItem(item)) return ReviveAllowed(item);
        HealItemRefused = true;
        fprintf(stderr, "[pokerace] item %u refused: the random event's closed pharmacy\n", item);
        return false;
    }
    // Potion to Revival Herb, the PP's (Ether to Max Elixir), Lava Cookie, Berry Juice, Sacred Ash
    // and Old Gateau: the Bag's medicine pocket but its vitamins and its few game-only ones; and the
    // berries that heal, Cheri to Sitrus and Figy to Iapapa (the same numbers in all four games).
    static bool IsHealItem(uint32_t item)
    {
        return (item >= 17 && item <= 44) || item == 54 || (item >= 149 && item <= 163);
    }
    // (The party screen's check, out of a battle: only the revives' rule. A healing item checked
    // counts as used for the bingo once it leaves the Bag soon after, EnteredBagRemove.)
    static void EnteredItemCheck(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        if (!g->RegistersExact()) return;
        if (!g->ReviveAllowed(g->Nds->ARM9.R[1])) g->Nds->ARM9.R[1] = 0;
        else if (IsHealItem(g->Nds->ARM9.R[1] & 0xFFFF)) g->HealArmed = g->Fw->CurrentFrame();
    }
    // An item used in a battle by the player (EnteredBattleItem, EnteredGen5BattleItem), for the
    // bingo: "without an item", and a healing one for "no potion all episode".
    void BattleItem(uint32_t item)
    {
        BattleItemUsed = true;
        if (IsHealItem(item)) HealsUsed++;
    }
    // A rod out (the games' fishing task or event, every frame of it; Black's and White's bite): a
    // wild battle soon after is a fished one (Fished).
    static void EnteredFishing(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        g->FishFrame = std::max<uint32_t>(g->Fw->CurrentFrame(), 1);
    }
    // "Pharmacie fermee" on the held berries (and Berry Juice) of the player's side: Gen 4 asks a
    // battler's held item's effect before each use (Battler_HeldItemEffect: its item, then that
    // item's data, ITEM_PARAM_HOLD_EFFECT, with no other item data asked between): for one of the
    // player's battlers (even: 0 and 2), the effect asked next is that of no item, so the berry
    // stays held, unused. (Never in a duel: Multiplayer clears NoHealItems, the two games must
    // play the same battle.)
    static void EnteredHeldEffect(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        g->HeldEffectAsked = g->NoHealItems && g->RegistersExact() && g->Nds->ARM9.R[1] % 2 == 0;
    }
    static void EnteredItemData(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        const bool asked = g->HeldEffectAsked;
        g->HeldEffectAsked = false;
        if (!asked || arm.R[2] != ItemHoldEffect || !IsHealItem(arm.R[1] & 0xFFFF)) return;
        if (g->HeldBerryLogged != arm.R[1]) // (asked at every check: said once a berry)
            fprintf(stderr, "[pokerace] held item %u ignored: the random event's closed pharmacy\n", arm.R[1] & 0xFFFF);
        g->HeldBerryLogged = arm.R[1];
        arm.R[1] = 0;
    }
    // Gen 5 gives a battling Pokemon's held item its handlers as it comes in (HAND_ITEM_AddFactor
    // (BtlPokeParam, item), Black 2's ItemEvent_AddItemCore: the same code in the four games):
    // none for a healing berry of the player's side (its monId under 6), which stays held, unused:
    // the handlers asked for the Master Ball, which has none. (Not for no item: the handlers'
    // table ends with item 0 and a null function, which the game would call.)
    // shortcut: a berry already in battle when the pharmacy closes still heals, and one that came
    // in while it was closed stays unused until it comes in again; good enough for one episode.
    static void EnteredGen5HeldItem(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        const uint32_t mon = arm.R[0], item = arm.R[1] & 0xFFFF;
        if (!g->NoHealItems || !IsHealItem(item) || !g->RegistersExact() || !g->InRam(mon) ||
            g->Nds->MainRAM[(mon + Gen5BattleMonId) & g->Nds->MainRAMMask] >= 6) return;
        arm.R[1] = MasterBall;
        fprintf(stderr, "[pokerace] held item %u ignored: the random event's closed pharmacy\n", item);
    }
    static void EnteredBattleItem(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        uint8_t* arg = g->RegistersExact() ? g->StackWord(g->Nds->ARM9.R[13]) : nullptr;
        uint32_t item;
        if (!arg) return;
        memcpy(&item, arg, 4);
        fprintf(stderr, "[pokerace] item %u used in a battle\n", item & 0xFFFF); // (rare: game.log shows the rule saw it)
        if (!g->ItemAllowed(item & 0xFFFF)) memset(arg, 0, 4); // (a u16 passed as a word)
        else g->BattleItem(item & 0xFFFF);
    }
    // `n` bytes of main RAM or of the stack, which the game keeps in the ARM9's data TCM (as
    // melonDS's own ARMv5::DataRead32 finds it); null elsewhere.
    uint8_t* Ptr(uint32_t a, uint32_t n) const
    {
        melonDS::ARMv5& arm = Nds->ARM9;
        if ((a & arm.DTCMMask) == arm.DTCMBase)
        {
            const uint32_t at = a & (melonDS::DTCMPhysicalSize - 1);
            return at + n <= melonDS::DTCMPhysicalSize ? arm.DTCM + at : nullptr;
        }
        return a >= 0x02000000 && a - 0x02000000 + n <= Nds->MainRAMMask + 1 ? Nds->MainRAM + (a & Nds->MainRAMMask) : nullptr;
    }
    uint8_t* StackWord(uint32_t a) const { return Ptr(a & ~3u, 4); }
    // The rare encounter (RareArmed, the wheel's bonus): the next random wild Pokemon the player can
    // catch is a rare one at its level. A random encounter rolled (TryGenerateWildMon: grass,
    // water, a rod) makes its Pokemon at once (CreateWildMon, the species in r0,
    // wild_encounters.c), the same frame; a scripted one (a legend, a gift battle) makes it with no
    // roll, so it is left alone. Not where no catch is possible (CanCatch: a Nuzlocke's zone done,
    // no Ball), nor two wild Pokemon at once (TryGenerateGrassEncounter_DoubleBattle first): the
    // bonus then waits for the next.
    static void EnteredWildRoll(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        if (g->RegistersExact()) g->WildRolled = g->Fw->CurrentFrame();
    }
    static void EnteredWildDouble(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        if (g->RegistersExact()) g->WildDouble = g->Fw->CurrentFrame();
    }
    static void EnteredWildMon(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        const uint32_t frame = g->Fw->CurrentFrame();
        if (g->WildRolled == frame) g->WildMade = frame; // (a random one: Rolled)
        if (!g->RareArmed || !g->CanCatch || !g->RegistersExact() || g->WildRolled != frame || g->WildDouble == frame) return;
        const uint32_t was = g->Nds->ARM9.R[0];
        g->Nds->ARM9.R[0] = RareSpecies();
        g->RareArmed = false;
        g->RareDone = true;
        fprintf(stderr, "[pokerace] rare encounter: species %u instead of %u\n", g->Nds->ARM9.R[0], was);
    }
    // One of the rare Pokemon: the organiser's for this game once the relay has sent them (SetRares,
    // with a rare encounter or a Migration), the game's own before (pokerace/games.py RARES, the same).
    static uint16_t RareSpecies()
    {
        static std::mt19937 rng { std::random_device {}() };
        std::lock_guard<std::mutex> lock(RareMutex());
        const std::vector<uint16_t>& rare = RareList();
        return rare[rng() % rare.size()];
    }
    static std::vector<uint16_t>& RareList()
    {
        static std::vector<uint16_t> rare { 133, 447, 443, 246, 147, 371, 374, 446, 175, 123, 131, 280 }; // Eevee, Riolu, Gible...
        return rare;
    }
    static std::mutex& RareMutex() // (the hooks draw on the emulation's thread, the relay's list comes in Frame)
    {
        static std::mutex m;
        return m;
    }
    // The same two in Gen 5 (pokebw2: src/ov036/enc_pokeset.c): FieldEncount_CreateWildPkm(pkm,
    // manager, param) makes each random wild Pokemon from its WildPkmParam (r2: the species, then
    // at +5 the form and at +6 the shiny lock), so the rare one is its species changed there, and
    // the shiny one its lock made WILD_SHINY_FORCED: the game then draws a shiny personality
    // itself. (Two at once, in dark grass: the first is the one. Black and White's lock has no forced
    // value: KnowsShiny leaves the wheel's shiny out there.)
    static void EnteredGen5Wild(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        g->WildMade = g->Fw->CurrentFrame(); // (a random one: Rolled)
        const uint32_t param = g->Nds->ARM9.R[2];
        if ((!g->RareArmed && !g->ShinyWanted()) || !g->RegistersExact() || !g->Ptr(param, 8)) return; // (Black and White's: on the stack)
        if (g->RareArmed && g->CanCatch)
        {
            const uint16_t was = g->Read16(param), rare = RareSpecies();
            g->Write16(param, rare);
            *g->Ptr(param + Gen5WildForm, 1) = 0;
            g->RareArmed = false;
            g->RareDone = true;
            fprintf(stderr, "[pokerace] rare encounter: species %u instead of %u\n", rare, was);
        }
        if (g->HasBalls && g->ShinyWanted())
        {
            g->Gen5Shiny(param);
            g->ShinyTaken();
            fprintf(stderr, "[pokerace] shiny: the next wild Pokemon made shiny\n");
        }
    }
    static constexpr uint32_t Gen5WildForm = 5, Gen5WildShinyLock = 6, Gen5ShinyForced = 1; // (WildPkmParam, WILD_SHINY_FORCED)
    // The wild Pokemon being made (FieldEncount_CreateWildPkm's WildPkmParam) made shiny: in Black 2
    // and White 2 by its lock, in Black and White by its personality (EnteredGen5Setup).
    void Gen5Shiny(uint32_t param)
    {
        if (Gen5.game->shinyLock) *Ptr(param + Gen5WildShinyLock, 1) = Gen5ShinyForced; // (the callers checked Ptr(param, 8))
        else Gen5PidShiny = true;
    }
    // Black and White's shiny: FieldEncount_CreateWildPkm makes its Pokemon with
    // POKE_TOOL_SetupPartyParamEx(pp, species, level, ids, 0, -1, personality, 0) (the personality
    // third on the stack, read in White's code), so that personality is made shiny with the player's
    // ids (r3): its low half and its bit 16 kept, so its gender and ability are the same.
    static void EnteredGen5Setup(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        if (!g->Gen5PidShiny || !g->RegistersExact()) return;
        // (Only the wild Pokemon's call, not a trainer's or a gift's: its return inside the function.)
        if (g->Gen5WildHook < 0 || arm.R[14] - (g->FuncAddr(g->Gen5WildHook) & ~1u) >= Gen5WildSize) return;
        uint8_t* at = g->StackWord(arm.R[13] + Gen5SetupPid);
        if (!at) return;
        uint32_t was;
        memcpy(&was, at, 4);
        static std::mt19937 rng { std::random_device {}() };
        const uint32_t ids = arm.R[3], low = was & 0xFFFF, mark = (ids & 0xFFFF) ^ (ids >> 16);
        const uint32_t r = (((mark ^ low) ^ (was >> 16)) & 1) | (rng() & 6); // (ids ^ high ^ low < 8: shiny)
        const uint32_t pid = ((mark ^ low ^ r) & 0xFFFF) << 16 | low;
        memcpy(at, &pid, 4);
        g->Gen5PidShiny = false;
        fprintf(stderr, "[pokerace] shiny: personality %08X instead of %08X\n", pid, was);
    }
    static constexpr uint32_t Gen5SetupPid = 8, Gen5WildSize = 0xC4; // (Black and White's FieldEncount_CreateWildPkm)

    // Gen 5's free frame (pokebw2's fieldmap_event.c): the field asks for an event each frame none
    // runs, and only when the player is between two steps, with no button pressed and the screen
    // not fading, does it ask CheckFunfestMissionEvent(gsys, field), which returns one or NULL. An
    // asked teleport is that event: the processor goes instead to EventMapChangeTeleport_Create(gsys)
    // (r0 already), which returns the game's own Teleport warp in its place, to the last Pokemon
    // Center the player went in (GetReturnLocationIdx, as the move's), and the field starts it.
    static void EnteredGen5Idle(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        if (g->FreeTaken) // (this one returns the Wi-Fi Club's event already: MpGive::Back)
        {
            g->FreeTaken = false;
            return;
        }
        if (g->Tp != TpAsked || !g->RegistersExact()) return;
        if (!g->TeleportAllowed())
        {
            g->Tp = TpRefused;
            return;
        }
        if (!g->Fw->Loaded(g->TeleportCreate)) return;
        g->Nds->ARM9.JumpTo(g->FuncAddr(g->TeleportCreate));
        g->Tp = TpStarted;
        fprintf(stderr, "[pokerace] teleport: the game's Teleport warp\n");
    }
    // The battle Bag's question (IsPokeBallTargetHiding(client), btl_client.c): against a Pokemon the
    // Nuzlocke forbids catching (NoCatchPid, the last wild one set up), it answers that the foe hides,
    // so the Bag refuses the Balls with its own words and keeps them, as Gen 4's EnteredBag.
    static void EnteredGen5Balls(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        const uint32_t pid = g->NoCatchPid.load();
        const bool banned = g->NoBalls; // (the random event's: against every Pokemon)
        if (!g->RegistersExact() || (!banned && (!pid || g->EnemyPid() != pid))) return;
        arm.R[0] = 1;
        arm.JumpTo(arm.R[14]);
        (banned ? g->BallsBanned : g->BagRefused) = true;
        fprintf(stderr, "[pokerace] %s: the Balls refused against %08X\n", banned ? "random event" : "Nuzlocke", g->EnemyPid());
    }
    // The game clear (EventGameClear_Create: the Champion beaten, the Hall of Fame next): the race's
    // finish line, said once the field is back (MpGen5::Read's league). A game started again after
    // it does not say it again: the relay keeps the finish.
    static void EnteredGen5Clear(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        g->Gen5.Cleared = true;
        fprintf(stderr, "[pokerace] the Champion beaten: the Hall of Fame\n");
    }
    // The battle's revives. Its Bag takes an item out as it is chosen and gives it back once the
    // turn's actions are chosen (btl_client.c, selItemWork_Reserve and _Quit); its use
    // (UseBagItem(flow, mon, item, ...), the item in r2, btl_server_flow_sub.c) takes it out for
    // good. One used by the player's side (the user's BattleMonCore monId under 6: the player's
    // client the first) that the race does not allow becomes no item, so it has no effect, in the
    // game's own words, and stays in the Bag; one allowed counts as used there (ReviveUsed, said
    // once the field is back, with the party the battle writes back: Multiplayer::Frame).
    static void EnteredGen5BattleItem(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        const uint32_t item = arm.R[2] & 0xFFFF, mon = arm.R[1];
        if (!g->RegistersExact() || !g->InRam(mon) || g->Nds->MainRAM[(mon + Gen5BattleMonId) & g->Nds->MainRAMMask] >= 6) return;
        if (g->NoHealItems && IsHealItem(item) && !g->ItemAllowed(item)) // (the random event's closed pharmacy)
        {
            arm.R[2] = 0;
            return;
        }
        if (!g->BlockRevives || !IsRevive(item)) return g->BattleItem(item);
        const uint32_t left = g->RevivesLeft();
        if (!g->ReviveAllowed(item))
        {
            arm.R[2] = 0;
            return;
        }
        g->BattleItem(item);
        g->Write16(left, g->Read16(left) - 1);
        g->ReviveArmed = 0;
        g->ReviveUsed = true;
        fprintf(stderr, "[pokerace] one of the wheel's revives used in a battle, %u left\n", g->Read16(left));
    }
    static constexpr uint32_t Gen5BattleMonId = 0x19; // (BattleMonCore: monId)
    static constexpr uint32_t ItemHoldEffect = 1;     // (Gen 4's ITEM_PARAM_HOLD_EFFECT)
    static constexpr uint32_t MasterBall = 1;         // (its item number, the same in all four games)
    bool HeldEffectAsked = false;    // (the emulation thread's: EnteredHeldEffect, EnteredItemData)
    uint32_t HeldBerryLogged = 0;
    // The wheel's shiny (ShinyArmed): the next random wild Pokemon (rolled this frame, as for the
    // rare encounter; not two at once) made shiny once the player has a Ball. Its personality is
    // given to Pokemon_InitWith (its fifth argument, "use it", then the sixth, on the stack:
    // pokemon.c, sub_02074044's): one is chosen with the player's IDs (the wild Pokemon's are set to
    // theirs) so that ids ^ high ^ low < 8, and the same nature, as Synchronize chose it.
    static void EnteredMonInit(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        const uint32_t frame = g->Fw->CurrentFrame(), sd = g->SaveData();
        if (!g->HasBalls || !sd || !g->RegistersExact() || g->WildRolled != frame || g->WildDouble == frame || !g->ShinyWanted()) return;
        uint8_t* use = g->StackWord(g->Nds->ARM9.R[13]);
        uint8_t* given = g->StackWord(g->Nds->ARM9.R[13] + 4);
        if (!use || !given) return;
        uint32_t was, flag = 1;
        memcpy(&was, given, 4);
        const uint32_t ids = g->Read32(sd + g->G->trainerIds), mark = (ids & 0xFFFF) ^ (ids >> 16);
        static std::mt19937 rng { std::random_device {}() };
        uint32_t pid = 0;
        for (int i = 0; i < 4096 && (!pid || pid % 25 != was % 25); i++)
        {
            const uint32_t low = rng() & 0xFFFF;
            pid = ((mark ^ low ^ (rng() & 7)) & 0xFFFF) << 16 | low;
        }
        memcpy(given, &pid, 4);
        memcpy(use, &flag, 4);
        g->ShinyTaken();
        fprintf(stderr, "[pokerace] shiny: personality %08X instead of %08X\n", pid, was);
    }

    // The wheel's "no healing" malus (NoHeal): a script's healing of the party (ScrCmd_HealParty,
    // scrcmd.c: the Pokemon Center's nurse, the player's mother) returns at once with FALSE, as it
    // would have, so the script goes on and its words are said, but the party is not healed. The
    // healing after a whole party's knock-out is not a script's: it still heals.
    static void EnteredScriptHeal(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        if (!g->NoHeal || !g->RegistersExact()) return;
        arm.R[0] = 0;
        arm.JumpTo(arm.R[14]);
        g->HealRefused = true;
        fprintf(stderr, "[pokerace] the party's healing refused (the wheel's malus)\n");
    }
    static void EnteredBagRemove(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        const uint32_t frame = g->Fw->CurrentFrame();
        if (g->HealArmed && g->RegistersExact() && IsHealItem(g->Nds->ARM9.R[1] & 0xFFFF) && frame - g->HealArmed <= ArmedFrames)
        {
            g->HealArmed = 0;
            g->HealsUsed++;
        }
        if (!g->ReviveArmed || !g->RegistersExact() || !IsRevive(g->Nds->ARM9.R[1])) return;
        const uint32_t left = g->RevivesLeft();
        if (left && g->Fw->CurrentFrame() - g->ReviveArmed <= ArmedFrames && g->Read16(left))
        {
            g->Write16(left, g->Read16(left) - 1);
            // (Said to the relay only now that it is spent, not when the game checked it: a revive
            // tried on a Pokemon it cannot help is kept. A Revive or Max Revive, the wheel's, leaves
            // the Bag as soon as it is chosen, before it heals (party_menu.c; a battle's Bag), so
            // Multiplayer says it before sending the party it brings round.)
            g->ReviveUsed = true;
            fprintf(stderr, "[pokerace] one of the wheel's revives used, %u left\n", g->Read16(left));
        }
        g->ReviveArmed = 0;
    }

    // The player's own move on a free frame (PlayerAvatar_MoveMain, from HandleFieldInput in
    // field_system.c: the field map running and no task, so no script, menu or warp, and no event
    // this frame). An asked teleport starts there, as the Bag's Escape Rope does, once the player
    // is between two steps (as the Start menu wants them: FieldInput_Update). The move is a direct
    // call (bl) to a function that returns nothing, so the processor is sent instead to
    // FieldSystem_CreateTask(fieldSystem, WarpWithEscapeRope, NULL), which returns where the move
    // would have (item_use_functions.c); the move is the next frame's.
    static void EnteredMove(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        if (!g->RegistersExact()) return;
        g->Warping = false; // (a free frame: no warp of this one's to make Teleport's, whatever became of it)
        if (g->Tp != TpAsked) return;
        const uint32_t fs = g->FieldSys, avatar = arm.R[0];
        if (!g->InRam(fs) || !g->InRam(avatar) || g->Read32(fs + g->G->avatar) != avatar) return;
        if (!g->TeleportAllowed())
        {
            g->Tp = TpRefused;
            return;
        }
        const uint32_t step = g->Read32(avatar + g->G->avatarMoveState);
        if (g->Read32(fs + FsTask) || (step != MoveNone && step != MoveEnd) || !g->Fw->Loaded(g->RopeInit)) return;
        arm.R[0] = fs;
        arm.R[1] = g->FuncAddr(g->RopeTask);
        arm.R[2] = 0;
        arm.JumpTo(g->FuncAddr(g->CreateTask));
        g->Tp = TpStarted;
        g->Warping = true;
        fprintf(stderr, "[pokerace] teleport: the game's warp from map %u\n", g->Read32(g->Read32(fs + g->G->location)) & 0xFFFF);
    }

    // A field task going on to its next function (FieldTask_InitJump: the task, the function and
    // its env in r0-r2). The one EnteredMove started goes on, in the same frame, to the Escape
    // Rope's warp (FieldWarp_EscapeRopeFadeOut in field_warp.c) with its FieldWarp just made,
    // which is made Teleport's there, before the race's auto-save can come between
    // (Multiplayer::AutoSaveStep). The game then plays Teleport's sound, fades to black and sends
    // the player to FieldOverworldState's black-out warp, the door of the last Pokemon Center they
    // went in (their home before the first), the bike or the surf put away there as need be
    // (field_map_change_flags.c, FieldSystem_InitFlagsWarp).
    static void EnteredJump(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        const melonDS::ARMv5& arm = g->Nds->ARM9;
        if (!g->Warping || !g->RegistersExact() || arm.R[1] != g->FuncAddr(g->RopeFadeOut)) return;
        g->Warping = false;
        const uint32_t warp = arm.R[2];
        if (g->Read32(warp + WarpState) == 0 && g->Read32(warp + WarpType) == WarpEscapeRope)
            g->Write32(warp + WarpType, WarpTeleport);
        else
            fprintf(stderr, "[pokerace] teleport: the warp at %08X is not the Escape Rope's that was expected\n", warp);
    }

    // HeartGold and SoulSilver's Escape Rope warp step (ov02_0224C1B8: the task, the FieldSystem and
    // the env in r0-r2, overlay_02_02248728.s): the one EnteredMove started goes on to Teleport's own
    // step instead (ov02_0224C840, the same arguments: the save's black-out spawn, the last Pokemon
    // Center's door, as Fly has it), with Teleport's arrival (the env's type, 2: as
    // FieldMoveTask_CreateTeleportEnvironment sets it).
    static void EnteredRopeWarp(void* user)
    {
        MpGame* g = static_cast<MpGame*>(user);
        melonDS::ARMv5& arm = g->Nds->ARM9;
        if (!g->Warping || !g->RegistersExact() || !g->InRam(arm.R[2])) return;
        g->Warping = false;
        g->Write32(arm.R[2] + RopeEnvType, RopeEnvTeleport);
        arm.JumpTo(g->FuncAddr(g->TeleportWarp));
        fprintf(stderr, "[pokerace] teleport: the Escape Rope's warp made Teleport's\n");
    }

    // Whether a hook sees the processor's registers as they are: with the JIT, only when its
    // dispatcher calls it, between two blocks (SsrWatch.h, Between).
    bool RegistersExact() const { return !Nds->IsJITEnabled() || melonDS::SsrWatch.Between; }
    uint32_t FuncAddr(int f) const { return Fw->Get(f).addr | (Fw->Get(f).thumb ? 1 : 0); }

    // The Teleport malus's parts (pokeplatinum): FieldSystem's task and mapLoadType (0: the
    // overworld), PlayerAvatar's playerMoveState (none, or a step's end), FieldTask's env,
    // FieldWarp's state and warpType, a MapHeader's size, flags (isFlyAllowed the top bit) and
    // count, and SaveData's body, its page table, the vars and flags' page and the flags after
    // the vars, FLAG_HAS_PARTNER among them.
    static constexpr uint32_t FsTask = 0x10, FsMapLoadType = 0x70;
    static constexpr uint32_t MoveNone = 0, MoveEnd = 3; // (playerMoveState's, the same in every Gen 4 game)
    static constexpr uint32_t RopeEnvType = 0x0C, RopeEnvTeleport = 2; // (HeartGold: FieldMoveTaskEnvironment's)
    static constexpr uint32_t TaskEnv = 0x0C, WarpState = 0x00, WarpType = 0x08, WarpEscapeRope = 0, WarpTeleport = 2;
    static constexpr uint32_t MapHeaderSize = 24, MapHeaderFlags = 0x14;
    static constexpr uint32_t VarsFlagsPage = 4;
    enum { TpNone, TpAsked, TpStarted, TpRefused };

public:
    // The organiser's rare Pokemon (the relay's, with a rare encounter or a Migration: Multiplayer),
    // those this game has (`most`: its last species), for RareSpecies; an empty list changes nothing.
    static void SetRares(const std::vector<uint16_t>& species, int most)
    {
        std::vector<uint16_t> kept;
        for (const uint16_t s : species)
            if (s >= 1 && s <= most) kept.push_back(s);
        if (kept.empty()) return;
        std::lock_guard<std::mutex> lock(RareMutex());
        RareList() = std::move(kept);
    }
    // The BattleSystem while a battle runs, or 0: its hook seen since the overworld's last ran. (The
    // hook skips frames, its Bag's and party screen's among them: the save's party read there, a
    // Pokemon the battle had revived looked dead again.) With no overworld hook: its hook lately.
    uint32_t Battle() const
    {
        if (BattleHook < 0 || !InRam(BattleSys)) return 0;
        const bool on = Hook >= 0 ? Fw->LastFrame(BattleHook) > Fw->LastFrame(Hook) : Fw->Ran(BattleHook, 2);
        return on ? BattleSys : 0;
    }
    // A revive allowed and not yet spent (ReviveAllowed, EnteredBagRemove): a battle's Bag heals
    // with it before it leaves the Bag, so Multiplayer holds the party till then (revive said first).
    bool RevivePending() const { return ReviveArmed && Fw->CurrentFrame() - ReviveArmed <= ArmedFrames; }
    // A battle's Party (battler 0 the player's, 1 the first foe's), or 0.
    uint32_t BattleParty(int battler) const
    {
        const uint32_t b = Battle();
        const uint32_t p = b ? Read32(b + G->battleParties + battler * 4) : 0;
        return InRam(p) ? p : 0;
    }
    // The foe's first Pokemon's personality in a battle (a Party's Pokemon from +8, the personality
    // their first word), or 0.
    uint32_t EnemyPid() const
    {
        if (Gen5.on) return Gen5.WildPid(); // (the last wild battle set up: MpGen5::EnteredWildSetup)
        const uint32_t p = BattleParty(1);
        return p && Read32(p + 4) ? Read32(p + 8) : 0;
    }
    std::atomic<uint32_t> NoCatchPid { 0 }; // the wild Pokemon the relay says may not be caught (Nuzlocke)
    std::atomic<bool> BagRefused { false };  // the Bag refused the Balls since Multiplayer last looked
    static constexpr uint32_t BattleType = 0x2C;        // BattleSystem: battleType (BATTLE_TYPE_*)
    static constexpr uint32_t BagOpponentHidden = 0x23; // BattleBagContext: opponentHidden

    // What the wheel may do to this game, from its table (Multiplayer::Capabilities): its save data
    // (money, the Bag, the party), its wild Pokemon (the rare encounter), its scripted healing.
    bool KnowsSaveData() const { return Gen5.on || (G && G->saveData); } // (Gen 5: MpGen5's money, Bag and party)
    // The game's table (what its save holds where, for mp_effects.h), or null.
    const auto* Table() const { return G; }
    // What this game does beyond the wheel's effects, for the relay's pages (pokerace/games.py,
    // FEATURES), as its table knows it: a list of JSON strings. (The Wi-Fi is Multiplayer's.)
    // A fifth-generation game (MpGen5's), its party Pokemon's size and its highest species.
    const MpGen5* Fifth() const { return Gen5.on ? &Gen5 : nullptr; }
    uint32_t MonStride() const { return Gen5.on ? MpGen5::MonSize : 0xEC; }
    int SpeciesMax() const { return Gen5.on ? 649 : 493; }
    // A Black 2 hack's species, numbered its own way after Genesect (basegame.h): the party and the
    // wild Pokemon go to the relay by their national numbers, up to Pecharunt.
    bool OwnSpecies = false;
    int National(int species) const { return OwnSpecies ? NationalSpecies(species) : species; }
    int NationalMax() const { return OwnSpecies ? 1025 : SpeciesMax(); }
    int Own(int national) const { return OwnSpecies ? HackSpecies(national) : national; }

    std::string Has() const
    {
        if (Gen5.on) return Gen5.Has();
        if (!G) return "";
        const bool sd = G->saveData != 0;
        const std::pair<bool, const char*> parts[] = { { G->camera != 0, "peers" }, { G->mapMatrix != 0, "map" },
            { sd && G->badges, "badges" }, { sd && G->money, "money" }, { sd && G->playTime, "playtime" },
            { sd && G->badges, "league" }, { sd && G->story, "progress" }, { sd, "party" },
            { sd && BattleHook >= 0 && BagHook >= 0, "encounters" } };
        std::string has;
        for (const auto& [known, name] : parts)
            if (known) has += std::string(has.empty() ? "\"" : ",\"") + name + "\"";
        return has;
    }
    // The pair of versions a game races with (pokerace/games.py, VERSIONS): HeartGold with
    // SoulSilver, Black with White, Black 2 with White 2; any other game is a pair of its own.
    static std::string Family(const std::string& code)
    {
        static const char* const pairs[][2] = { { "IPG", "IPK" }, { "IRA", "IRB" }, { "IRD", "IRE" } };
        const std::string three = code.substr(0, 3);
        for (const auto& p : pairs)
            if (three == p[0]) return p[1];
        return three;
    }
    bool KnowsWildMons() const
    {
        return Gen5WildHook >= 0 || (G && G->wildMonHook && G->wildRollHook && Fw && Fw->Find(G->wildMonHook) >= 0);
    }
    bool CanRefuseHealing() const { return Gen5HealHook >= 0 || (G && G->healHook && Fw && Fw->Find(G->healHook) >= 0); }
    bool KnowsShiny() const { return (Gen5WildHook >= 0 && (Gen5.game->shinyLock || Gen5PidHook >= 0)) || (KnowsWildMons() && G && G->monInitHook && Fw->Find(G->monInitHook) >= 0); }

    // The race's revives (ReviveAllowed): Revive, Max Revive, Revival Herb and Sacred Ash.
    static bool IsRevive(uint32_t item) { return item == 28 || item == 29 || item == 37 || item == 44; }
    std::atomic<bool> BlockRevives { false };  // in a race (Multiplayer): only the wheel's revives
    std::atomic<bool> ReviveRefused { false }; // a revive refused since Multiplayer last looked
    std::atomic<bool> ReviveUsed { false };    // one of the wheel's revives used since Multiplayer last looked
    std::atomic<bool> RareArmed { false };     // the next random wild Pokemon a rare one (EnteredWildMon)
    std::atomic<bool> RareDone { false };      // one made rare since Multiplayer last looked
    std::atomic<bool> CanCatch { true };       // a catch possible here, with a Ball (Multiplayer, each frame)
    std::atomic<bool> HasBalls { false };      // a Ball in the Bag (Multiplayer, each frame)
    std::atomic<bool> ShinyArmed { false };    // the next random wild Pokemon shiny (EnteredMonInit)
    std::atomic<bool> ShinyDone { false };     // one made shiny since Multiplayer last looked
    std::atomic<int> MapNow { -1 };            // the player's map (Multiplayer, each frame), for an owed shiny

    // A Soul-Link teammate's shiny owes this player one in its zone (server.py, Hub._owe_shiny): the
    // next random wild Pokemon on one of these maps made shiny, as the wheel's anywhere.
    // One zone's maps each; the relay sends the ones still owed again when the game reconnects.
    void OweShiny(const std::vector<uint16_t>& maps)
    {
        std::lock_guard<std::mutex> lock(OwedMutex);
        if (maps.empty()) Owed.clear();
        else if (std::find(Owed.begin(), Owed.end(), maps) == Owed.end()) Owed.push_back(maps);
    }
    void ClearOwedShiny() { OweShiny({}); }
    // The hooks' (the emulation thread's): whether this wild Pokemon is to be shiny, then that it was.
    bool ShinyWanted()
    {
        if (ShinyArmed) return true;
        std::lock_guard<std::mutex> lock(OwedMutex);
        return OwedHere() != Owed.end();
    }
    void ShinyTaken()
    {
        {
            std::lock_guard<std::mutex> lock(OwedMutex);
            auto here = OwedHere();
            if (here != Owed.end()) Owed.erase(here); // (the owed one where it is owed: the wheel's still waits)
            else ShinyArmed = false;
        }
        ShinyDone = true;
    }
    std::vector<std::vector<uint16_t>>::iterator OwedHere() // (OwedMutex held)
    {
        int map = MapNow;
        return std::find_if(Owed.begin(), Owed.end(), [map](const std::vector<uint16_t>& zone) {
            return std::find(zone.begin(), zone.end(), map) != zone.end(); });
    }
    std::mutex OwedMutex;
    std::vector<std::vector<uint16_t>> Owed; // (OwedMutex)
    std::atomic<bool> NoHeal { false };        // the scripted healing refused (Multiplayer, each frame)
    std::atomic<bool> HealRefused { false };   // a healing refused since Multiplayer last looked
    // The random events that change the game's rules (MpEffects' Mods, Multiplayer each frame), and
    // what they refused since Multiplayer last looked.
    std::atomic<bool> NoBalls { false }, NoHealItems { false };
    std::atomic<bool> BallsBanned { false }, HealItemRefused { false };
    // The bingo's (pokerace/bingo.py), since Multiplayer last looked: a trainer's party made (a
    // trainer battle), its prize paid (won), a foe given experience (beaten), an item used in a
    // battle (MpRules sets the first three), the Balls thrown, the healing items used; and the frame
    // a rod was last out (EnteredFishing).
    std::atomic<bool> TrainerMet { false }, TrainerWon { false }, FoeBeaten { false }, BattleItemUsed { false };
    std::atomic<int> BallsThrown { 0 }, HealsUsed { 0 };
    std::atomic<uint32_t> FishFrame { 0 };
    // A wild battle that a rod brought (the fishing's last frame shortly before: the bite, then
    // the battle's start).
    bool Fished() const { return FishFrame && Fw && Fw->CurrentFrame() - FishFrame <= FishFrames; }
    // A wild battle the field rolled shortly before (grass, a cave, water, a rod: EnteredGen5Wild,
    // EnteredWildMon), not a script's (a legend met on the map): the relay's static clause goes by
    // how the battle came, as a randomised ROM puts legends in the grass (pokerace/rules.py).
    std::atomic<uint32_t> WildMade { 0 };
    bool Rolled() const { return WildMade && Fw && Fw->CurrentFrame() - WildMade <= RolledFrames; }
    static constexpr uint32_t RolledFrames = 600; // (the roll to the battle's start, in game frames: a few seconds)
    // What this game tells the bingo of the Bag, the Pokedex and the rods, each as `,"what"` (with
    // MpRules' Bingo: Multiplayer::Capabilities, pokerace/games.py's BINGO).
    std::string Bingo() const
    {
        const bool items = Gen5.on ? Gen5Revives
                                   : CanRefuseHealItems() && G->bagRemoveHook && Fw->Find(G->bagRemoveHook) >= 0;
        const bool dex = Gen5.on || (G && G->saveData && G->dex);
        return std::string(items ? ",\"items\"" : "") + (dex ? ",\"dex\"" : "") + (Fishing ? ",\"fishing\"" : "");
    }
    bool CanRefuseBalls() const { return BagHook >= 0 || Gen5BallsHook >= 0; }
    bool CanRefuseHealItems() const
    {
        if (Gen5.on) return Gen5Revives; // (the party screen's check, the Bag's and the battle's use)
        return G && G->itemCheckHook && G->battleItemHook && Fw && Fw->Find(G->itemCheckHook) >= 0 && Fw->Find(G->battleItemHook) >= 0;
    }
    // Where the save keeps how many of the wheel's revives may still be used (an unused var of the
    // game's, VAR_UNUSED_0x411C: it goes with the save, auto-save or not), or 0.
    uint32_t RevivesLeft() const
    {
        if (Gen5.on) return Gen5Revives ? Gen5.RevivesLeft() : 0; // (a var no script of Black 2 or White 2 uses)
        const uint32_t vars = G && G->itemCheckHook && G->revivesVar ? VarsFlags(SaveData()) : 0;
        return vars ? vars + (G->revivesVar - VarFirst) * 2 : 0;
    }
    // The save's vars and flags (VarsFlags: the vars, a u16 each from VAR 0x4000, then the flags),
    // where its table of blocks puts them (SaveData_SaveTable, its fourth), or 0.
    uint32_t VarsFlags(uint32_t sd) const { return sd ? sd + G->saveBody + Read32(sd + G->savePages + VarsFlagsPage * 16) : 0; }

    // How far the story is, from 0 to 100 (the Hall of Fame entered), for the wheel: the relay
    // gives one well ahead of the others more maluses, one behind more bonuses. The furthest of the
    // story's milestones reached, so going back somewhere as the story asks is no step back.
    int Progress(uint32_t sd, int badges, int league) const
    {
        if (league == 1) return 100;
        const uint32_t flags = VarsFlags(sd) + G->varsFlagsFlags;
        int best = 0;
        for (const Milestone& m : *G->story)
        {
            const bool reached = m.flag ? Nds->MainRAM[(flags + m.flag / 8) & Nds->MainRAMMask] & (1 << (m.flag % 8)) : badges >= m.badges;
            if (reached) best = std::max(best, (int)m.percent);
        }
        return best;
    }

    // Where the game would let the player fly away (FieldMoves_CheckFly, field_move_tasks.c, the
    // badge aside): a map that allows it (MapHeader_IsFlyAllowed: not a building, a cave, the
    // Great Marsh, Spear Pillar, the Distortion World...), the overworld's own maps (not the
    // Underground or a link room), and no partner along (Cheryl in Eterna Forest...). Teleport's
    // own rule also leaves out the towns, only because walking there is as quick.
    bool TeleportAllowed() const
    {
        if (Gen5.on) return CanTeleport && Gen5.TeleportAllowed(); // (where its zone allows Fly, no partner along)
        const uint32_t fs = Fs(), sd = SaveData();
        if (!CanTeleport || !InRam(fs) || !sd || Read32(fs + FsMapLoadType) != 0) return false;
        const uint32_t map = Read32(Read32(fs + G->location)) & 0xFFFF;
        if (map >= G->mapHeaderCount || !(Read32(G->mapHeaders + map * MapHeaderSize + MapHeaderFlags) & G->flyMask)) return false;
        const uint32_t flags = VarsFlags(sd) + G->varsFlagsFlags;
        return !(Nds->MainRAM[(flags + G->partnerFlag / 8) & Nds->MainRAMMask] & (1 << (G->partnerFlag % 8)));
    }
    // The Teleport malus (Multiplayer::ApplyEffects): asked, it waits for the player's next free
    // frame (EnteredMove) while the place allows it. True once the game has started its warp (ok)
    // or the place does not allow it (not ok).
    bool Teleport(bool& ok)
    {
        if (Tp == TpNone || Tp == TpAsked) Tp = TeleportAllowed() ? TpAsked : TpRefused;
        if (Tp == TpAsked) return false;
        ok = Tp == TpStarted;
        Tp = TpNone;
        return true;
    }

    bool InRam(uint32_t a) const { return a >= 0x02000000 && a <= 0x02000000 + Nds->MainRAMMask - 3; }

    static float Dot(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
    static void Cross(const float* a, const float* b, float* out)
    {
        out[0] = a[1] * b[2] - a[2] * b[1];
        out[1] = a[2] * b[0] - a[0] * b[2];
        out[2] = a[0] * b[1] - a[1] * b[0];
    }
    static void Normalise(float* v)
    {
        const float l = std::sqrt(Dot(v, v));
        if (l > 0)
            for (int i = 0; i < 3; i++) v[i] /= l;
    }

    const Gen4* G = nullptr;
    MpGen5 Gen5; // (a fifth-generation game: on, and G null)
    int Gen5WildHook = -1, Gen5HealHook = -1; // (its FieldEncount_CreateWildPkm and its script's healing, watched)
    int Gen5IdleHook = -1, TeleportCreate = -1; // (its free frame, watched; EventMapChangeTeleport_Create)
    int Gen5BallsHook = -1;                     // (its battle Bag's question whether the foe hides, watched)
    int Gen5PidHook = -1;                       // (Black and White's POKE_TOOL_SetupPartyParamEx, for the shiny)
    std::atomic<bool> Gen5PidShiny { false };   // (the next wild Pokemon's personality made shiny there)
    bool Gen5Revives = false;                 // (the four functions of its revives watched)
    melonDS::NDS* Nds = nullptr;
    FuncWatch* Fw = nullptr;
    int Hook = -1;
    uint32_t FieldSys = 0; // the FieldSystem the hook was last given
    int BattleHook = -1;
    uint32_t BattleSys = 0; // the BattleSystem the battle's hook was last given
    int BagHook = -1;
    bool CanTeleport = false; // the Teleport malus's functions found (Platinum)
    int CreateTask = -1, RopeTask = -1, RopeInit = -1, RopeFadeOut = -1, TeleportWarp = -1;
    std::atomic<int> Tp { TpNone }; // the Teleport malus: TpNone, asked, started or refused
    bool Warping = false;           // (emulation thread) EnteredMove's warp, not yet made Teleport's
    bool FreeTaken = false;         // (emulation thread) this free frame's check returns MpGive's Wi-Fi Club event
    uint32_t ReviveArmed = 0; // (emulation thread) the frame a revive was last allowed, 0: none since
    uint32_t HealArmed = 0;   // (emulation thread) the frame a healing item was last checked, 0: none since
    bool Fishing = false;     // a rod's function watched (the bingo's fishing)
    static constexpr uint32_t FishFrames = 300; // (the bite to the battle's start: two seconds or so)
    int LastProgress = -1;    // the story's progress last written to the log
    uint32_t WildRolled = 0;  // (emulation thread) the frame a random wild encounter was last rolled
    uint32_t WildDouble = 0;  // (emulation thread) the frame two wild Pokemon were last rolled at once
    static constexpr uint32_t ArmedFrames = 600;
};
