// PokeRace: the legend of a streak of missions' end ("givemon", pokerace/strategy.py), given to the
// party as the game's own gift scripts give a Pokemon, by calling the function they call:
//  - Platinum: Pokemon_GiveMonFromScript(heap, saveData, species, level, item, metLocation, metTerrain)
//    (pokeplatinum, unk_02054884.c; ScrCmd_GivePokemon's);
//  - HeartGold, SoulSilver: GiveMon(heap, saveData, species, level, form, ability, item, metLocation,
//    encounterType) (pokeheartgold, script_pokemon_util.c; ScrCmd_GiveMon's);
//  - Black, White: SCRCMD_PROC_AddMonToParty(gameData, spec) (aletheia, scrcmd_proc.c);
//  - Black 2, White 2: addPkmToParty(gameData, params) (pokebw2, scrcmd_pokemon.c); spec and params
//    alike for what is set here: heap, species, form, level, item, then 2, 2, 2 (as the game
//    chooses) and the Poke Ball, as the scripts' simple gift sets them.
// Each makes the Pokemon at its level (its moves, full HP, the player as its trainer), adds it to the
// party if there is room and fills the Pokedex; nothing waits on the screen.
//
// The call is made from the player's free frame (the field running with no script, menu or warp):
// as that function (MpGame's teleport hook: PlayerAvatar_MoveMain, _MoveControl; Gen 5's free-frame
// event check) is entered, its arguments are kept, the gift's set, the stack lowered for the ones
// that go there, and the processor sent to the gift function with the free frame's function as its
// return address. Back there, entered again, all of it is put back as it was and the function runs
// as it would have. A full party: the legend waits for a place.
//
// The duel's trip to the Wi-Fi Club (Black 2, White 2: "club", server.py's duel_action) is the same
// call to another function: the one the Pokemon Center's counter calls (s015D_NetConnectWiFiClub),
// GameEvent_CreateOverlayDelegate(gsys, the Club's overlay, EventWifiClub_CreateFromArgs, {field, 1}),
// which loads the overlay and returns the Club's event. Back, the free frame's check returns that
// event in its place, as the Teleport malus's does (MpGame::EnteredGen5Idle), and the field starts
// it: the field closes, the Club opens, and once the player leaves it the field opens again where
// they were (EventWifiClub_Callback, EventFieldOpen_CreateHeadless).
//
// What the Club then sees, for the duel's result (TakeNews, pokerace/server.py's club_report):
//  - the player's "no" to its connection: the Club's login (WifiLoginProc_Init, its WifiLoginParam's
//    serviceId the Club's, its mode the first login's) left at a question (WifiLogin_StateRunCallback)
//    without its connection ever started (WifiLogin_StateStartNet); a connection that fails after a
//    "yes" is no "no". The Club then closes, and the player is back where they were;
//  - a battle there over: the game adds it to the friend's record (WifiList_AddFriendRecord(list,
//    index, wins, losses, draws), event_wificlub.c's STEP_BATTLE_END), one win or one loss (a
//    forfeit is a loss, event_make.c); a draw adds nothing.
#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "funcwatch.h"
#include "mp_game.h"

class MpGive
{
public:
    // Before MpGame::Init, so that its hook on the free frame's function comes first: back from the
    // gift, the registers are the game's again before MpGame's own hooks look at them.
    void Init(const std::string& code, FuncWatch* fw, std::vector<std::string>& names, MpGame& game)
    {
        Game = &game;
        Fw = fw;
        if (!fw) return;
        const bool gen5 = code.compare(0, 2, "IR") == 0;
        const bool hgss = code.compare(0, 3, "IPK") == 0 || code.compare(0, 3, "IPG") == 0;
        Kind = gen5 ? KindGen5 : hgss ? KindHgss : KindPt;
        Target = fw->Find(gen5 ? (Has("addPkmToParty") ? "addPkmToParty" : "SCRCMD_PROC_AddMonToParty")
                          : hgss ? "GiveMon" : "Pokemon_GiveMonFromScript");
        if (gen5)
        {
            HeapOf = fw->Find(Has("Field_GetHeapID") ? "Field_GetHeapID" : "FIELDMAP_GetHeapId");
            // (Black and White have no Funfest mission check; their Pass Power check is the free frame's.)
            Free = fw->Find(Has("CheckFunfestMissionEvent") ? "CheckFunfestMissionEvent" : "CheckPassPowerDepletedEvent");
            Delegate = fw->Find("GameEvent_CreateOverlayDelegate");
            ClubMake = fw->Find("EventWifiClub_CreateFromArgs");
            const std::string& ov = ClubMake >= 0 ? fw->Get(ClubMake).module : std::string();
            ClubOverlay = ov.compare(0, 2, "ov") == 0 ? atoi(ov.c_str() + 2) : -1;
            WatchClub(fw, names);
        }
        else
            Free = fw->Find(hgss ? "PlayerAvatar_MoveControl" : "PlayerAvatar_MoveMain");
        if (Target < 0 || Free < 0 || (gen5 && HeapOf < 0)) return;
        names.push_back(fw->Get(Free).name);
        fw->AddOnEnter(Free, &MpGive::EnteredFree, this);
        On = true;
    }

    // Whether this game can give a Pokemon (its caps' "givemon").
    bool Can() const { return On; }

    // Multiplayer, each frame while a "givemon" waits: false while it does (asked, the call under way,
    // the party full); true once it is done, ok if the Pokemon is in the party.
    bool Give(int species, int level, bool& ok)
    {
        if (State == Idle && species <= 0) // (none the game knows: said done, not given)
        {
            ok = false;
            return true;
        }
        if (State == Idle)
        {
            Species = species;
            Level = level;
        }
        return Run(false, ok);
    }

    // Whether this game can take its player to the Wi-Fi Club (its caps' "club").
    bool CanClub() const { return On && Delegate >= 0 && ClubMake >= 0 && ClubOverlay >= 0; }

    // Multiplayer, each frame while a "club" waits: as Give, ok once the game has the Club's event.
    bool Club(bool& ok) { return Run(true, ok); }

    // What the Wi-Fi Club saw of its player since asked last (Black 2, White 2): a NEWS_*.
    enum { NEWS_NONE, NEWS_REFUSED, NEWS_WON, NEWS_LOST };
    int TakeNews() { return News.exchange(NEWS_NONE); }

private:
    static constexpr uint32_t LoginService = 0x0C, LoginMode = 0x14; // WifiLoginParam's serviceId and mode
    static constexpr uint32_t ServiceWifiClub = 10, ModeNormal = 0;  // WIFILOGIN_SERVICE_WIFI_CLUB, WIFILOGIN_MODE_NORMAL

    void WatchClub(FuncWatch* fw, std::vector<std::string>& names)
    {
        // (Every Club battle at level 50, whatever rule the players pick: the game's rule table.
        // Black and White have the same table, read by their own function: overlay 99's.)
        RuleLoad = fw->Find(Has("WifiP2PMatch_LoadRegulation") ? "WifiP2PMatch_LoadRegulation" : "WIFICLUB_LoadPickedRegulation");
        if (RuleLoad >= 0)
        {
            names.push_back(fw->Get(RuleLoad).name);
            fw->AddOnEnter(RuleLoad, &MpGive::EnteredRuleLoad, this);
        }
        const int login = fw->Find("WifiLoginProc_Init"), net = fw->Find("WifiLogin_StateStartNet");
        const int left = fw->Find("WifiLogin_StateRunCallback"), record = fw->Find("WifiList_AddFriendRecord");
        if (login < 0 || net < 0 || left < 0 || record < 0) return;
        for (int f : { login, net, left, record }) names.push_back(fw->Get(f).name);
        fw->AddOnEnter(login, &MpGive::EnteredLogin, this);
        fw->AddOnEnter(net, &MpGive::EnteredLoginNet, this);
        fw->AddOnEnter(left, &MpGive::EnteredLoginLeft, this);
        fw->AddOnEnter(record, &MpGive::EnteredRecord, this);
    }

    // WifiP2PMatch_LoadRegulation(wk, which) reads the Club battle's regulation file from a table of
    // 8, by mode + rule * 4: { 5, 6, 7, 8 } for "No Restrictions", { 0x18 .. 0x1B } for "Flat Battle",
    // every Pokemon at level 50 (pokebw2, wifi_p2pmatch.c, sWifiP2PMatchRegulationFiles; Black's and
    // White's overlay 99 has the same, read by WIFICLUB_LoadPickedRegulation). The first
    // four made the Flat ones, both rules are Flat: the race's duels are at level 50 (25 November
    // 2026), and the code sent to the other game is a Flat one too. The overlay comes back from the
    // ROM each time the Club opens, so the table is written again at each load.
    static void EnteredRuleLoad(void* user)
    {
        MpGive* g = static_cast<MpGive*>(user);
        static constexpr uint32_t Files[8] = { 5, 6, 7, 8, 0x18, 0x19, 0x1A, 0x1B };
        static constexpr uint32_t Reach = 0x20000; // (the overlay's code and data after the function)
        auto table = [g](uint32_t a) {
            for (int i = 0; i < 8; i++)
            {
                const uint32_t v = g->Game->Read32(a + i * 4);
                if (v != Files[i] && !(i < 4 && v == Files[i + 4])) return false;
            }
            return true;
        };
        const uint32_t from = g->Fw->Get(g->RuleLoad).addr & ~3u;
        if (!g->RuleTable || !table(g->RuleTable))
        {
            g->RuleTable = 0;
            for (uint32_t a = from; a < from + Reach && g->Game->InRam(a + 31); a += 4)
                if (table(a)) { g->RuleTable = a; break; }
            if (!g->RuleTable)
            {
                fprintf(stderr, "[pokerace] club: the battle rules' table not found, the players choose the level\n");
                return;
            }
        }
        if (g->Game->Read32(g->RuleTable) == Files[0])
        {
            for (int i = 0; i < 4; i++) g->Game->Write32(g->RuleTable + i * 4, Files[i + 4]);
            fprintf(stderr, "[pokerace] club: battles at level 50 (Flat Battle), whatever the rule chosen\n");
        }
    }
    int RuleLoad = -1;
    uint32_t RuleTable = 0; // (emulation thread) where the Club's overlay holds its rules' table

    // WifiLoginProc_Init(proc, seq, param, work), as a login starts: the Club's first login only (not
    // its retries after an error), its "yes" not said yet.
    static void EnteredLogin(void* user)
    {
        MpGive* g = static_cast<MpGive*>(user);
        if (!g->Game->RegistersExact()) return;
        const uint32_t param = g->Game->Nds->ARM9.R[2];
        g->ClubLogin = g->Game->InRam(param) && g->Game->Read32(param + LoginService) == ServiceWifiClub &&
                       g->Game->Read32(param + LoginMode) == ModeNormal;
        g->SaidYes = false;
    }
    static void EnteredLoginNet(void* user) { static_cast<MpGive*>(user)->SaidYes = true; }
    static void EnteredLoginLeft(void* user)
    {
        MpGive* g = static_cast<MpGive*>(user);
        if (!g->ClubLogin || g->SaidYes) return;
        g->ClubLogin = false;
        g->News = NEWS_REFUSED;
        fprintf(stderr, "[pokerace] club: the player said no to the connection\n");
    }
    static void EnteredRecord(void* user)
    {
        MpGive* g = static_cast<MpGive*>(user);
        if (!g->Game->RegistersExact())
        {
            fprintf(stderr, "[pokerace] club: a friend's record added, its registers not exact: the organiser says who won\n");
            return;
        }
        const uint32_t wins = g->Game->Nds->ARM9.R[2], losses = g->Game->Nds->ARM9.R[3];
        if (wins + losses != 1) return; // (a trade's, a draw's: no battle won or lost)
        g->News = wins ? NEWS_WON : NEWS_LOST;
        fprintf(stderr, "[pokerace] club: a battle %s\n", wins ? "won" : "lost");
    }

    bool ClubLogin = false, SaidYes = false; // (emulation thread) the Club's login watched, its "yes" said
    std::atomic<int> News { NEWS_NONE };
    enum { Idle, Asked, Calling, Given, Failed };
    enum { KindPt, KindHgss, KindGen5 };
    static constexpr uint32_t Frame = 0x40;          // the stack lowered for the arguments
    static constexpr uint32_t HeapField2 = 11;       // (Gen 4's HEAP_ID_FIELD2, as the scripts')
    static constexpr uint32_t EncounterGift = 24;    // (GiveMon's encounter type, as ScrCmd_GiveMon's)
    static constexpr uint32_t MaxCallFrames = 600;   // a call not back by then is not coming back

    bool Has(const char* name) const { return Fw->Find(name) >= 0; }

    // One call at a time: the other one's waits until it is done.
    bool Run(bool club, bool& ok)
    {
        const int s = State.load();
        if (s == Idle)
        {
            ClubJob = club;
            State = Asked;
            return false;
        }
        if (club != ClubJob || s == Asked || s == Calling) return false;
        ok = s == Given;
        State = Idle;
        return true;
    }

    static void EnteredFree(void* user)
    {
        MpGive* g = static_cast<MpGive*>(user);
        // shortcut: with the JIT, the return entry is taken to be a block's start (registers exact), as
        // a return is; seen so in SoulSilver, Black 2 and White. A return entry that were not would
        // leave the call's registers in place: upgrade if a game ever logs no "in the party" line.
        if (!g->Game->RegistersExact()) return;
        if (g->State == Calling) g->Back();
        else if (g->State == Asked) g->Call();
    }

    // Back from the gift function (the free frame's function entered again, with the stack the call
    // had): the game's registers as they were, its function then runs as it would have.
    void Back()
    {
        melonDS::ARMv5& arm = Game->Nds->ARM9;
        if (arm.R[13] != CallSp)
        {
            if (Fw->CurrentFrame() - CallFrame > MaxCallFrames)
            {
                fprintf(stderr, "[pokerace] givemon: the game never came back from the gift\n");
                State = Failed;
            }
            return;
        }
        const uint32_t result = arm.R[0];
        const bool given = result != 0;
        for (int i = 0; i < 4; i++) arm.R[i] = Saved[i];
        arm.R[12] = Saved[4];
        arm.R[13] = Saved[5];
        arm.R[14] = Saved[6];
        State = given ? Given : Failed;
        if (ClubJob)
        {
            // (The Club's event, returned by the free frame's check in place of its own: the field starts it.)
            if (given)
            {
                arm.R[0] = result;
                arm.JumpTo(arm.R[14]);
                Game->FreeTaken = true;
            }
            fprintf(stderr, "[pokerace] club: %s\n", given ? "the game's Wi-Fi Club event, from the free frame" : "refused by the game");
            return;
        }
        fprintf(stderr, "[pokerace] givemon: species %d level %d %s\n", Species, Level, given ? "in the party" : "refused by the game");
    }

    // The gift, from a free frame with room in the party.
    void Call()
    {
        MpGame& g = *Game;
        melonDS::ARMv5& arm = g.Nds->ARM9;
        if (g.Tp != MpGame::TpNone) return;
        if (ClubJob)
        {
            CallClub();
            return;
        }
        if (!Fw->Loaded(Target) || (Kind == KindGen5 && !Fw->Loaded(HeapOf))) return;
        const uint32_t party = g.PartyAddr();
        if (!party || g.Read32(party + 4) >= 6) return; // (a full party: the legend waits)
        uint32_t heap = HeapField2, owner = 0;
        if (Kind == KindGen5)
        {
            const uint32_t gsys = g.Gen5.Read32(g.Gen5.GameSystem);
            const uint32_t field = g.InRam(gsys) ? g.Read32(gsys + MpGen5::GsysField) : 0;
            owner = g.Gen5.GameData();
            if (!g.InRam(field) || !owner || !FieldHeap(field, heap))
            {
                if (HeapLogged) State = Failed; // (an accessor not understood: it never will be)
                return;
            }
        }
        else
        {
            const uint32_t fs = g.Fs();
            owner = g.SaveData();
            if (!owner || !g.InRam(fs) || g.Read32(fs + MpGame::FsTask)) return; // (no field task: no script or warp)
        }
        const uint32_t sp = (arm.R[13] - Frame) & ~7u;
        uint32_t stack[Frame / 4] = {};
        uint32_t args[4] = { heap, owner, (uint32_t)Species, (uint32_t)Level };
        if (Kind == KindPt)
        {
            stack[0] = 0;              // no held item
            stack[1] = 0;              // the met location
            stack[2] = EncounterGift;  // the met terrain
        }
        else if (Kind == KindHgss)
        {
            stack[0] = 0;              // the form
            stack[1] = 0;              // the ability: as the game chooses
            stack[2] = 0;              // no held item
            stack[3] = 0;              // the met location
            stack[4] = EncounterGift;
        }
        else // (Gen 5: its spec, or params, on the stack; the game data and it as the arguments)
        {
            stack[0] = heap;           // heapId (u16) and its padding
            stack[1] = (uint32_t)Species;
            stack[2] = 0;              // the form
            stack[3] = (uint32_t)Level;
            stack[4] = 0;              // no held item
            stack[5] = stack[6] = stack[7] = 2; // gender, nature (ability), shine: as the game chooses
            stack[8] = 4;              // the Poke Ball
            args[0] = owner;
            args[1] = sp;
        }
        for (uint32_t i = 0; i < Frame / 4; i++)
        {
            uint8_t* w = g.StackWord(sp + i * 4);
            if (!w) return;
            memcpy(w, &stack[i], 4);
        }
        for (int i = 0; i < 4; i++) Saved[i] = arm.R[i];
        Saved[4] = arm.R[12];
        Saved[5] = arm.R[13];
        Saved[6] = arm.R[14];
        for (int i = 0; i < 4; i++) arm.R[i] = args[i];
        arm.R[13] = CallSp = sp;
        arm.R[14] = g.FuncAddr(Free);
        CallFrame = Fw->CurrentFrame();
        State = Calling;
        arm.JumpTo(g.FuncAddr(Target));
        fprintf(stderr, "[pokerace] givemon: species %d level %d, the game's gift called\n", Species, Level);
    }

    // The Wi-Fi Club's event asked of the game, as the Pokemon Center's counter asks it (above).
    void CallClub()
    {
        MpGame& g = *Game;
        melonDS::ARMv5& arm = g.Nds->ARM9;
        const uint32_t gsys = g.Gen5.Read32(g.Gen5.GameSystem);
        const uint32_t field = g.InRam(gsys) ? g.Read32(gsys + MpGen5::GsysField) : 0;
        const uint32_t sp = (arm.R[13] - 8) & ~7u;
        // (1: the field's entrance fade once the Club is over, which the counter's script, passing 0,
        // makes itself; without it the field opens again on a black screen.)
        const uint32_t args[2] = { field, 1 };
        uint8_t* w0 = g.StackWord(sp);
        uint8_t* w1 = g.StackWord(sp + 4);
        if (!g.InRam(field) || !w0 || !w1) return;
        memcpy(w0, &args[0], 4);
        memcpy(w1, &args[1], 4);
        for (int i = 0; i < 4; i++) Saved[i] = arm.R[i];
        Saved[4] = arm.R[12];
        Saved[5] = arm.R[13];
        Saved[6] = arm.R[14];
        arm.R[0] = gsys;
        arm.R[1] = (uint32_t)ClubOverlay;
        arm.R[2] = g.FuncAddr(ClubMake);
        arm.R[3] = sp;
        arm.R[13] = CallSp = sp;
        arm.R[14] = g.FuncAddr(Free);
        CallFrame = Fw->CurrentFrame();
        State = Calling;
        arm.JumpTo(g.FuncAddr(Delegate));
        fprintf(stderr, "[pokerace] club: the game's Wi-Fi Club asked (overlay %d)\n", ClubOverlay);
    }

    // The field's heap (Gen 5): its accessor's own instruction says where the field keeps it
    // (FIELDMAP_GetHeapId, Field_GetHeapID: "ldr r0, [r0, #n]" or "ldrh", then "bx lr").
    bool FieldHeap(uint32_t field, uint32_t& heap)
    {
        const auto& f = Fw->Get(HeapOf);
        const uint16_t op = Game->Read32(f.addr) & 0xFFFF, next = Game->Read32(f.addr + 2) & 0xFFFF;
        const uint32_t imm = (op >> 6) & 31;
        if (f.thumb && next == 0x4770 && (op & 0xF83F) == 0x6800) heap = Game->Read32(field + imm * 4);
        else if (f.thumb && next == 0x4770 && (op & 0xF83F) == 0x8800) heap = Game->Read32(field + imm * 2) & 0xFFFF;
        else
        {
            if (!HeapLogged) fprintf(stderr, "[pokerace] givemon: the field's heap not understood (%04X %04X)\n", op, next);
            HeapLogged = true;
            return false;
        }
        heap &= 0xFFFF;
        return heap != 0;
    }

    MpGame* Game = nullptr;
    FuncWatch* Fw = nullptr;
    bool On = false, HeapLogged = false;
    int Kind = KindPt, Target = -1, Free = -1, HeapOf = -1;
    int Delegate = -1, ClubMake = -1, ClubOverlay = -1; // (Gen 5: the Wi-Fi Club's event and its overlay)
    bool ClubJob = false; // the call asked: the Club's (true) or the gift's
    std::atomic<int> State { Idle };
    int Species = 0, Level = 0;
    uint32_t Saved[7] = {}, CallSp = 0, CallFrame = 0;
};
