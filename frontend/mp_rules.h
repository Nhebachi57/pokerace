// PokeRace: the random events that change a game's rules (pokerace/episodes.py, MOD_KINDS): the
// wild Pokemon's level, species, rate and shine, the trainers' levels, the experience, the prize
// money, the shops' prices, the catch rate and the battles' weather.
//
// Each is a hook on one of the game's functions (FuncWatch::AddOnEnter), found by its name in the
// game's function table, that changes the arguments as the function is entered, or returns at once
// with its own answer. Multiplayer::Frame sets the factors from MpEffects' Mods each frame: at 100
// (a mode at 0) a hook leaves the game alone. Where each is:
//  - Black 2, White 2 (pokebw2) and Black, White (aletheia): the Pass Powers' own functions for the
//    experience, the prize money, the prices and the catch rate (PassPower_Apply*, GPOWER_Apply*:
//    the value in r0, returned changed); the encounter roll's rate (r2); each random wild Pokemon's
//    WildPkmParam (FieldEncount_CreateWildPkm, r2; its EncountManager in r1 says a random one); the
//    battle's weather from the field's; a trainer's party (TrainerUtil_LoadParty, TR_TOOL_BuildParty)
//    making each Pokemon at its level (r2 of PokeParty_CreatePkm, POKE_TOOL_SetupPartyParamEx).
//  - Platinum (pokeplatinum), HeartGold and SoulSilver (pokeheartgold): the wild Pokemon made after
//    a roll (species r0, level r1), the roll's rate (r1), the trainer's party (its class in the
//    battle's FieldBattleDTO) making each at its level (r2), the BattleContext's experience once the
//    battle script has worked it out and its prize money multiplier, the price an item's data gives
//    a shop and the catch rate a species' data gives the catch, and the field's weather a battle asks.
#pragma once
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <iterator>
#include <random>
#include <string>
#include <vector>

#include "funcwatch.h"
#include "mp_game.h"
#include "mp_sprites.h"

class MpRules
{
public:
    // The factors in hundredths (100: as the game has it), from MpEffects' Mods each frame.
    std::atomic<int> WildLv { 100 }, WildRate { 100 }, TrainerLv { 100 }, Exp { 100 }, Prize { 100 }, Prices { 100 }, Catch { 100 };
    std::atomic<int> WildMode { 0 };    // the wild Pokemon's species: 1 a rare one in WildParam, 2 of type WildParam, 3 any
    std::atomic<int> WildParam { 0 };
    std::atomic<int> ShinyEvery { 0 };  // one random wild Pokemon in so many shiny (0: as the game has it)
    std::atomic<int> LeadersOnly { 0 }; // the trainers' levels for the Gym Leaders, the Elite Four and the Champion only
    std::atomic<int> Weather { 0 };     // every battle's: 1 rain, 2 sun, 3 sand (0: the field's)

    // Before MpGame::Init: the wheel's rare encounter and shiny, on the same functions, then come
    // after the events' and win.
    void Init(const std::string& code, FuncWatch* fw, std::vector<std::string>& names, MpGame& game)
    {
        Game = &game;
        Fw = fw;
        Gen5 = code.compare(0, 2, "IR") == 0;
        Bw1 = code.compare(0, 3, "IRA") == 0 || code.compare(0, 3, "IRB") == 0;
        Hgss = code.compare(0, 3, "IPK") == 0 || code.compare(0, 3, "IPG") == 0;
        if (!fw) return;
        static const Hook gen5[] = { { "FieldEncount_CreateWildPkm", &OnWild5, PartWild },
            { "EncSys_CheckRNGEncounter", &OnRate, PartRate }, { "FIELD_ENCOUNT_CheckEncountRoll", &OnRate, PartRate },
            { "TrainerUtil_LoadParty", &OnTrainer5, PartTrainer }, { "TR_TOOL_BuildParty", &OnTrainer5, PartTrainer },
            { "PokeParty_CreatePkm", &OnTrainerMon, PartTrainerMon }, { "POKE_TOOL_SetupPartyParamEx", &OnTrainerMon, PartTrainerMon },
            { "PassPower_ApplyEXP", &OnExp5, PartExp }, { "GPOWER_ApplyExpRate", &OnExp5, PartExp },
            { "PassPower_ApplyPrizeMoney", &OnPrize5, PartPrize }, { "GPOWER_ApplyPrizeMoney", &OnPrize5, PartPrize },
            { "PassPower_ApplyBargain", &OnPrice5, PartPrice }, { "GPOWER_ApplyShopPrice", &OnPrice5, PartPrice },
            { "PassPower_ApplyCapture", &OnCatch5, PartCatch }, { "GPOWER_ApplyCaptureRate", &OnCatch5, PartCatch },
            { "ConvFieldWeatherToBtl", &OnWeather, PartWeather }, { "FIELD_ENCOUNT_GetBattleWeather", &OnWeather, PartWeather } };
        static const Hook platinum[] = { { "CreateWildMon", &OnWild4, PartWild },
            { "CreateWildMonShinyWithGenderOrNature", &OnWild4, PartWild }, { "ShouldGetRandomEncounter", &OnRate, PartRate },
            { "TrainerData_BuildParty", &OnTrainer4, PartTrainer }, { "Pokemon_InitWith", &OnTrainerMon, PartTrainerMon },
            { "BtlCmd_CalcExpGain", &OnExpAsk4, PartExpAsk }, { "BtlCmd_StartGetExpTask", &OnExp4, PartExp },
            { "BtlCmd_PayPrizeMoney", &OnPrize4, PartPrize }, { "Shop_GetItemPrice", &OnPriceAsk4, PartPriceAsk },
            { "Item_Get", &OnPrice4, PartPrice }, { "BattleScript_CalcCatchShakes", &OnCatchAsk4, PartCatchAsk },
            { "SpeciesData_GetValue", &OnCatch4, PartCatch }, { "BattleSystem_GetFieldWeather", &OnWeather, PartWeather } };
        static const Hook hgss[] = { { "GenerateWildNonShinyAndAddToParty", &OnWild4, PartWild },
            { "GenerateWildShinyAndAddToParty", &OnWild4, PartWild }, { "FieldSystem_EncounterRateRoll", &OnRate, PartRate },
            { "CreateNPCTrainerParty", &OnTrainer4, PartTrainer }, { "CreateMon", &OnTrainerMon, PartTrainerMon },
            { "BtlCmd_CalcExpGain", &OnExpAsk4, PartExpAsk }, { "BtlCmd_StartGetExpTask", &OnExp4, PartExp },
            { "BtlCmd_PayPrizeMoney", &OnPrize4, PartPrize }, { "ShopMenu_GetItemPrice", &OnPriceAsk4, PartPriceAsk },
            { "GetItemAttr_PreloadedItemData", &OnPrice4, PartPrice }, { "BattleSystem_CalculateBallShakes", &OnCatchAsk4, PartCatchAsk },
            { "GetPersonalAttr", &OnCatch4, PartCatch }, { "BattleSystem_GetWeather", &OnWeather, PartWeather } };
        const Hook* first = Gen5 ? gen5 : Hgss ? hgss : platinum;
        const size_t count = Gen5 ? std::size(gen5) : Hgss ? std::size(hgss) : std::size(platinum);
        for (const Hook* h = first; h != first + count; h++)
        {
            const int f = fw->Find(h->name);
            if (f < 0) continue;
            names.push_back(h->name);
            fw->AddOnEnter(f, h->fn, this);
            Found |= 1u << h->part;
            if (h->part == PartTrainer) TrainerFunc = f;
        }
        if (Gen5 && !Bw1) RateConfigFunc = fw->Find("EncSys_GetEncountRateConfig");
    }

    // The ROM's tables: each species' types (its personal data: Gen 5 a/0/1/6, HeartGold a/0/0/2,
    // Platinum pl_personal.narc, the types at +6 and +7), for "a wild Pokemon of a type"; the fifth
    // generation's trainers' classes (its trainer data, the class at +1), for the Gym Leaders.
    void LoadRom(const std::string& romPath)
    {
        const char* personal = Gen5 ? "a/0/1/6" : Hgss ? "a/0/0/2" : "poketool/personal/pl_personal.narc";
        std::vector<uint8_t> narc, entry;
        if (Game && MpSprites::RomFile(romPath, personal, narc))
            for (int s = 1; s <= Game->SpeciesMax(); s++)
                if (MpSprites::NarcMember(narc, s, entry) && entry.size() > 7)
                {
                    ByType[std::min<int>(entry[6], TypeCount - 1)].push_back(s);
                    if (entry[7] != entry[6]) ByType[std::min<int>(entry[7], TypeCount - 1)].push_back(s);
                    Typed = true;
                }
        if (Gen5 && MpSprites::RomFile(romPath, Bw1 ? "a/0/9/2" : "a/0/9/1", narc))
            for (size_t t = 0; MpSprites::NarcMember(narc, t, entry); t++)
                Classes.push_back(entry.size() > 1 ? entry[1] : 0xFF);
        const std::string kinds = Kinds();
        fprintf(stderr, "[pokerace] the random events' rules here: %s\n", kinds.empty() ? "none" : kinds.c_str() + 1);
    }

    // The kinds of MOD_KINDS this game can do, each as `,"kind"` (Multiplayer::Capabilities).
    std::string Kinds() const
    {
        if (!Game) return "";
        std::string kinds;
        const auto add = [&](bool ok, const char* kind) {
            if (ok) kinds += std::string(",\"") + kind + "\"";
        };
        const bool wild = Has(PartWild) && Game->KnowsWildMons();
        add(wild, "wildlv");
        add(wild && Typed, "wildspecies");
        add(wild && Game->KnowsShiny(), "shinyrate");
        add(Has(PartRate), "wildrate");
        add(Has(PartTrainer) && Has(PartTrainerMon) && (!Gen5 || !Classes.empty()), "trainerlv");
        add(Has(PartExp) && (Gen5 || Has(PartExpAsk)), "exp");
        add(Has(PartPrize), "prize");
        add(Has(PartPrice) && (Gen5 || Has(PartPriceAsk)), "prices");
        add(Has(PartCatch) && (Gen5 || Has(PartCatchAsk)), "catchrate");
        add(Has(PartWeather), "weather");
        return kinds;
    }

    // What these hooks tell the bingo (MpGame's TrainerMet and the rest), each as `,"what"`
    // (Multiplayer::Capabilities, pokerace/games.py's BINGO): trainers met and beaten, wild Pokemon
    // beaten (the experience they give), the Balls thrown.
    std::string Bingo() const
    {
        const bool trainers = Has(PartTrainer) && Has(PartPrize), beaten = Has(Gen5 ? PartExp : PartExpAsk);
        const bool balls = Has(Gen5 ? PartCatch : PartCatchAsk);
        return std::string(trainers ? ",\"trainers\"" : "") + (beaten ? ",\"beaten\"" : "") + (balls ? ",\"balls\"" : "");
    }

    // `v` times `pct` hundredths, rounded, within [lo, hi].
    static uint32_t Scaled(uint32_t v, int pct, uint32_t lo, uint32_t hi)
    {
        const uint64_t s = ((uint64_t)v * (uint32_t)std::max(pct, 0) + 50) / 100;
        return (uint32_t)std::clamp<uint64_t>(s, lo, hi);
    }

private:
    enum Part { PartWild, PartRate, PartTrainer, PartTrainerMon, PartExpAsk, PartExp, PartPrize, PartPriceAsk, PartPrice,
                PartCatchAsk, PartCatch, PartWeather };
    struct Hook
    {
        const char* name;
        void (*fn)(void*);
        Part part;
    };
    static constexpr int TypeCount = 18;
    // (The EncountManager's, the same in the four: its encounter type, 0xFF for a scripted battle;
    // and the WildPkmParam's level.)
    static constexpr uint32_t Gen5EncType = 0x08, Gen5Scripted = 0xFF, Gen5WildLevel = 4;
    // (The BattleContext's, the same in Platinum and HeartGold: the experience each Pokemon that
    // fought gains and each with an Exp. Share, and the prize money's multiplier.)
    static constexpr uint32_t CtxGainedExp = 0x9C, CtxSharedExp = 0xA0, CtxPrizeMul = 0x2168;
    // (A FieldBattleDTO's trainers, from +0x28, each 0x34 long, their class their second byte.)
    static constexpr uint32_t DtoTrainerClass = 0x29, DtoTrainerSize = 0x34;
    // (The battle types whose catch is not the Balls' sum: the Safari Zone's and Pal Park's.)
    static constexpr uint32_t NotBallCatch = 0x600;
    static constexpr uint32_t CatchRateParam = 8, MaxCatchFx = 0xFF000; // (the catch rate's data param; 255 in fx32: caught)

    static MpRules& Of(void* user) { return *static_cast<MpRules*>(user); }
    bool Has(Part p) const { return (Found >> p) & 1; }
    uint32_t Frame() const { return Fw->CurrentFrame(); }
    // A question asked (the frame `at`, 0: none) whose answer is still awaited: the data it loads
    // comes from the cartridge, which takes a frame or two (SoulSilver's catch rate: two).
    bool Recent(uint32_t at) const { return at && Frame() - at <= AskFrames; }
    // A Ball thrown (the bingo's), once: the hook may run twice for one throw (seen in SoulSilver,
    // one more a battle), and a throw takes far longer than AskFrames.
    void Thrown()
    {
        if (!ThrowFrame || Frame() - ThrowFrame > AskFrames) Game->BallsThrown++;
        ThrowFrame = Frame();
    }
    uint8_t Read8(uint32_t a) const
    {
        const uint8_t* p = Game->Ptr(a, 1);
        return p ? *p : 0;
    }
    void Write8(uint32_t a, uint8_t v)
    {
        if (uint8_t* p = Game->Ptr(a, 1)) *p = v;
    }
    // A function answers at once: r0 its result, back to its caller.
    void Return(uint32_t r0)
    {
        melonDS::ARMv5& arm = Game->Nds->ARM9;
        arm.R[0] = r0;
        arm.JumpTo(arm.R[14]);
    }
    uint32_t Rng() { return Random(); }
    bool WildOn() const { return WildLv != 100 || WildMode || ShinyEvery; }
    bool ShinyRoll()
    {
        const int every = ShinyEvery;
        return every > 0 && Rng() % every == 0;
    }
    // The species the event makes a random wild Pokemon (0: its own).
    uint16_t EventSpecies()
    {
        const int mode = WildMode, param = WildParam;
        if (mode == 1) return Rng() % std::max(param, 1) == 0 ? MpGame::RareSpecies() : 0;
        if (mode == 3) return 1 + Rng() % Game->SpeciesMax();
        if (mode != 2) return 0;
        // (The relay's types are the fifth generation's ids; the fourth has its ??? type at 9.)
        const int type = std::clamp(param, 0, 16) + (!Gen5 && param >= 9 ? 1 : 0);
        const std::vector<uint16_t>& of = ByType[type];
        return of.empty() ? 0 : of[Rng() % of.size()];
    }
    bool IsLeader(int cls) const
    {
        static const std::vector<int> b2w2 = { 112, 113, 114, 115, 116, 117, 118, 119, 78, 79, 80, 81, 193 };
        static const std::vector<int> bw1 = { 10, 11, 12, 19, 20, 21, 22, 23, 54, 55, 56, 78, 79, 80, 81, 89 };
        static const std::vector<int> platinum = { 62, 64, 74, 75, 76, 77, 78, 79, 65, 66, 67, 68, 69 };
        static const std::vector<int> hgss = { 66, 67, 70, 72, 73, 74, 75, 76, 98, 103, 104, 105, 106, 107, 108, 110, 87, 88, 89,
                                               112, 86, 109 };
        const std::vector<int>& of = Gen5 ? (Bw1 ? bw1 : b2w2) : Hgss ? hgss : platinum;
        return std::find(of.begin(), of.end(), cls) != of.end();
    }
    // A trainer's party being made: its Pokemon's levels (OnTrainerMon) once its data is loaded
    // (Recent), if its class is one the event changes.
    void TrainerParty(int cls)
    {
        if (TrainerLv == 100) return;
        TrainerFrame = Frame();
        TrainerOk = !LeadersOnly || IsLeader(cls);
        fprintf(stderr, "[pokerace] random event: a trainer of class %d, its levels %s\n", cls, TrainerOk ? "changed" : "kept");
    }

    // The fifth generation's random wild Pokemon (FieldEncount_CreateWildPkm(pkm, manager, param)).
    static void OnWild5(void* user)
    {
        MpRules& r = Of(user);
        MpGame& g = *r.Game;
        const uint32_t manager = g.Nds->ARM9.R[1], param = g.Nds->ARM9.R[2];
        g.Gen5PidShiny = false; // (a shiny the last one did not get is not this one's: MpGame::EnteredGen5Wild, after, may ask again)
        // (Both on the stack in Black and White: Ptr finds the data TCM too.)
        if (!r.WildOn() || !g.RegistersExact() || !g.Ptr(param, 8) || g.Read32(manager + Gen5EncType) == Gen5Scripted) return;
        const uint16_t was = g.Read16(param), species = r.EventSpecies();
        if (species)
        {
            g.Write16(param, species);
            r.Write8(param + MpGame::Gen5WildForm, 0);
        }
        const uint8_t level = r.Read8(param + Gen5WildLevel);
        r.Write8(param + Gen5WildLevel, (uint8_t)Scaled(level, r.WildLv, 1, 100));
        const bool shiny = r.ShinyRoll() && g.KnowsShiny();
        if (shiny)
        {
            g.Gen5Shiny(param);
            g.ShinyDone = true;
        }
        fprintf(stderr, "[pokerace] random event: wild species %u level %u (were %u, %u)%s\n", g.Read16(param),
                r.Read8(param + Gen5WildLevel), was, level, shiny ? ", shiny" : "");
    }
    // The fourth generation's: CreateWildMon(species, level, ...) and its kin, after a roll this frame
    // (MpGame's EnteredWildRoll, EnteredWildDouble). Its shiny is the wheel's (MpGame::EnteredMonInit).
    static void OnWild4(void* user)
    {
        MpRules& r = Of(user);
        MpGame& g = *r.Game;
        melonDS::ARMv5& arm = g.Nds->ARM9;
        const uint32_t frame = r.Frame();
        if (!r.WildOn() || !g.RegistersExact() || (g.WildRolled != frame && g.WildDouble != frame)) return;
        const uint32_t was = arm.R[0] & 0xFFFF, level = arm.R[1] & 0xFF;
        if (const uint16_t species = r.EventSpecies()) arm.R[0] = species;
        arm.R[1] = Scaled(level, r.WildLv, 1, 100);
        const bool shiny = r.ShinyRoll() && g.KnowsShiny();
        if (shiny) g.ShinyArmed = true;
        fprintf(stderr, "[pokerace] random event: wild species %u level %u (were %u, %u)%s\n", arm.R[0], arm.R[1], was, level,
                shiny ? ", shiny" : "");
    }
    // The encounter roll: Gen 5's rate in r2, Gen 4's in r1 (the games stop at 100). None: no encounter.
    static void OnRate(void* user)
    {
        MpRules& r = Of(user);
        const int pct = r.WildRate;
        if (pct == 100 || !r.Game->RegistersExact()) return;
        if (pct <= 0) return r.Return(0);
        if (r.RateConfigFunc >= 0 && pct >= 150) return r.RampRate(pct);
        uint32_t& rate = r.Game->Nds->ARM9.R[r.Gen5 ? 2 : 1];
        rate = Scaled(r.Gen5 ? rate : rate & 0xFF, pct, 0, 100);
    }
    // Black 2 and White 2 pass their encounter state's rate, which starts at 1 after a battle, stays
    // without a roll for a few steps, then climbs by steps (EncSys_UpdateEncountRate, by the terrain's
    // config [added, every so many steps, most, steps without a roll]): a higher rate alone gave 1.6
    // times the battles. Each step counts as pct/100 instead: the state's counters moved on as the
    // game would, the roll made as many times: 3.0 times the battles for every config simulated, 2.3
    // measured on Route 19 (after a battle, its first roll has no exact registers and its counters
    // start again a step late).
    void RampRate(int pct)
    {
        melonDS::ARMv5& arm = Game->Nds->ARM9;
        const uint32_t sys = arm.R[0], state = arm.R[1], type = arm.R[3];
        if (type >= 5) return; // (no config: no encounter)
        const uint32_t table = Game->Read32((Fw->Get(RateConfigFunc).addr & ~1u) + RateConfigTable);
        uint8_t index = Read8(Game->Read32(sys + 0xC) + type) - 1;
        const uint32_t cfg = table + (index < 12 ? index : 0) * 4;
        const uint32_t before = std::max<uint32_t>(Game->Read16(state + 0x10), 1);
        const int times = (pct + 50) / 100;
        for (int i = 1; i < times; i++)
        {
            const uint32_t steps = Game->Read32(state + 8);
            if (steps >= 0xA000) break;
            Game->Write32(state + 8, steps + 1);
            if (steps + 1 <= Read8(cfg + 3)) continue;
            Write8(state + 6, Read8(state + 6) + Read8(state + 7));
            if (Read8(state + 6) < Read8(cfg + 1)) continue;
            Write8(state + 6, 0);
            Game->Write16(state + 0x10, std::min<uint32_t>(Game->Read16(state + 0x10) + Read8(cfg), Read8(cfg + 2)));
        }
        // (r2 is the state's rate with the field's changes, Cleanse Tag and the like: kept in proportion.)
        const uint32_t rate = std::min<uint32_t>(arm.R[2] * Game->Read16(state + 0x10) / before, 100);
        arm.R[2] = rate;
        if (Game->Read32(state + 8) <= Read8(cfg + 3)) return; // (the game rolls none either)
        double miss = 1;
        for (int i = 1; i < times; i++) miss *= 1 - (rate + 1) / 100.0;
        if (Rng() % 10000 >= miss * 10000) Return(1); // (the other rolls; the game makes its own)
    }
    // A trainer's party: Gen 5's trainer id in r0 (its class from the ROM's trainer data), Gen 4's
    // FieldBattleDTO in r0 and the battler in r1.
    // (Each also a trainer battle for the bingo: MpGame's TrainerMet, and so on for the prize money,
    // the experience and the Balls below, before their events' factors.)
    static void OnTrainer5(void* user)
    {
        MpRules& r = Of(user);
        const uint32_t id = r.Game->Nds->ARM9.R[0];
        r.Game->TrainerMet = true;
        if (r.Game->RegistersExact()) r.TrainerParty(id < r.Classes.size() ? r.Classes[id] : -1);
    }
    static void OnTrainer4(void* user)
    {
        MpRules& r = Of(user);
        melonDS::ARMv5& arm = r.Game->Nds->ARM9;
        r.Game->TrainerMet = true;
        if (r.Game->RegistersExact() && arm.R[1] < 4) r.TrainerParty(r.Read8(arm.R[0] + DtoTrainerClass + DtoTrainerSize * arm.R[1]));
    }
    // Each Pokemon of the party, made by the party's own function (its call there: the return address
    // inside it) at the level in r2, its stats worked out from it.
    static void OnTrainerMon(void* user)
    {
        MpRules& r = Of(user);
        melonDS::ARMv5& arm = r.Game->Nds->ARM9;
        if (r.TrainerLv == 100 || !r.TrainerOk || !r.Recent(r.TrainerFrame) || !r.Game->RegistersExact()) return;
        const uint32_t from = r.Fw->Get(r.TrainerFunc).addr, back = arm.R[14] & ~1u;
        // (The party functions' sizes: TR_TOOL_BuildParty and TrainerUtil_LoadParty 0x4E0,
        // TrainerData_BuildParty 0x410, CreateNPCTrainerParty 0x494.)
        const uint32_t size = r.Gen5 ? 0x4E0 : r.Hgss ? 0x494 : 0x410;
        if (back < from || back >= from + size) return;
        arm.R[2] = Scaled(arm.R[2] & 0xFFFF, r.TrainerLv, 1, 100);
    }
    // The Pass Powers' (Gen 5): the value in r0, which they return changed.
    // (The prize money only after a win: pokebw2's FixPrizeMoney, from the trainer's exit sequence.)
    static void OnExp5(void* user)
    {
        Of(user).Game->FoeBeaten = true;
        Of(user).ScaleR0("experience", Of(user).Exp, 1, 0xFFFFFFFF);
    }
    static void OnPrize5(void* user)
    {
        Of(user).Game->TrainerWon = true;
        Of(user).ScaleR0("prize money", Of(user).Prize, 0, 0xFFFFFFFF);
    }
    static void OnPrice5(void* user) { Of(user).ScaleR0("price", Of(user).Prices, 1, 999999); }
    static void OnCatch5(void* user)
    {
        MpRules& r = Of(user);
        r.Thrown();
        uint32_t& rate = r.Game->Nds->ARM9.R[0];
        const int pct = r.Catch;
        if (pct == 100 || !r.Game->RegistersExact() || (int32_t)rate <= 0) return;
        const uint32_t was = rate;
        rate = Scaled(rate, pct, 0, pct > 100 ? std::max(rate, MaxCatchFx) : rate); // (no more than a sure catch)
        fprintf(stderr, "[pokerace] random event: catch rate %.1f instead of %.1f\n", rate / 4096.0, was / 4096.0);
    }
    void ScaleR0(const char* what, int pct, uint32_t least, uint32_t most)
    {
        uint32_t& v = Game->Nds->ARM9.R[0];
        if (pct == 100 || !Game->RegistersExact() || !v) return;
        const uint32_t was = v;
        v = Scaled(v, pct, pct > 0 ? least : 0, most);
        fprintf(stderr, "[pokerace] random event: %s %u instead of %u\n", what, v, was);
    }
    // Gen 4's experience: worked out by the battle script's CalcExpGain, given by the task its next
    // command starts (StartGetExpTask(battleSys, ctx)), from the BattleContext.
    static void OnExpAsk4(void* user)
    {
        MpRules& r = Of(user);
        r.Game->FoeBeaten = true;
        if (r.Game->RegistersExact()) r.ExpAsked = r.Exp != 100;
    }
    static void OnExp4(void* user)
    {
        MpRules& r = Of(user);
        const uint32_t ctx = r.Game->Nds->ARM9.R[1];
        if (!r.ExpAsked || !r.Game->RegistersExact()) return;
        r.ExpAsked = false;
        for (const uint32_t at : { CtxGainedExp, CtxSharedExp })
            if (const uint32_t v = r.Game->Read32(ctx + at)) r.Game->Write32(ctx + at, Scaled(v, r.Exp, r.Exp > 0 ? 1 : 0, 0x7FFFFFFF));
        fprintf(stderr, "[pokerace] random event: experience %u\n", r.Game->Read32(ctx + CtxGainedExp));
    }
    // Gen 4's prize money (PayPrizeMoney(battleSys, ctx)): its multiplier (the Amulet Coin's) times
    // the event's, before the money is worked out.
    static void OnPrize4(void* user)
    {
        MpRules& r = Of(user);
        const uint32_t at = r.Game->Nds->ARM9.R[1] + CtxPrizeMul;
        r.Game->TrainerWon = true; // (the battle script pays it only for a trainer beaten)
        if (r.Prize == 100 || !r.Game->RegistersExact()) return;
        r.Game->Write32(at, Scaled(r.Game->Read32(at), r.Prize, 0, 0xFFFF));
    }
    // Gen 4's shop: the price of an item it asks for in Pokedollars (the shop's currency byte 0, not
    // the Battle Points') is its data's price, read just after; the data is loaded for the question.
    static void OnPriceAsk4(void* user)
    {
        MpRules& r = Of(user);
        const uint32_t money = r.Game->Nds->ARM9.R[0] + (r.Hgss ? 0x283 : 0x245);
        if (r.Prices != 100 && r.Game->RegistersExact() && r.Read8(money) == 0) r.PriceAsked = r.Frame();
    }
    static void OnPrice4(void* user)
    {
        MpRules& r = Of(user);
        melonDS::ARMv5& arm = r.Game->Nds->ARM9;
        if (!r.Recent(r.PriceAsked) || arm.R[1] != 0 || !r.Game->RegistersExact()) return; // (param 0: the price)
        r.PriceAsked = 0;
        r.Game->Write16(arm.R[0], (uint16_t)Scaled(r.Game->Read16(arm.R[0]), r.Prices, 1, 0xFFFF));
    }
    // Gen 4's catch: the species' catch rate its Balls' sum asks for (the data loaded for it).
    static void OnCatchAsk4(void* user)
    {
        MpRules& r = Of(user);
        const uint32_t type = r.Game->Read32(r.Game->Nds->ARM9.R[0] + MpGame::BattleType);
        r.Thrown();
        if (r.Catch != 100 && r.Game->RegistersExact() && !(type & NotBallCatch)) r.CatchAsked = r.Frame();
    }
    static void OnCatch4(void* user)
    {
        MpRules& r = Of(user);
        melonDS::ARMv5& arm = r.Game->Nds->ARM9;
        if (!r.Recent(r.CatchAsked) || arm.R[1] != CatchRateParam || !r.Game->RegistersExact()) return;
        r.CatchAsked = 0;
        const uint32_t at = arm.R[0] + CatchRateParam; // (the data's catch rate, its byte 8)
        const uint8_t was = r.Read8(at);
        r.Write8(at, (uint8_t)Scaled(was, r.Catch, 1, 255));
        fprintf(stderr, "[pokerace] random event: catch rate %u instead of %u\n", r.Read8(at), was);
    }
    // The battle's weather, asked of the field: the event's instead (BTL_WEATHER_* in Gen 5, the
    // overworld's weather ids in Gen 4).
    static void OnWeather(void* user)
    {
        MpRules& r = Of(user);
        const int w = r.Weather;
        if (w < 1 || w > 3 || !r.Game->RegistersExact()) return;
        static const uint32_t gen5[] = { 2, 1, 4 }, platinum[] = { 2, 1001, 10 }, hgss[] = { 1, 1001, 7 };
        r.Return((r.Gen5 ? gen5 : r.Hgss ? hgss : platinum)[w - 1]);
    }

    MpGame* Game = nullptr;
    FuncWatch* Fw = nullptr;
    bool Gen5 = false, Bw1 = false, Hgss = false;
    uint32_t Found = 0; // the parts found (1 << Part)
    int TrainerFunc = -1;
    int RateConfigFunc = -1; // (Black 2 / White 2: their encounter rate configs, RampRate)
    static constexpr uint32_t RateConfigTable = 0x20; // (that function's literal: the configs' address)
    std::vector<uint16_t> ByType[TypeCount]; // the species of each type
    bool Typed = false;
    std::vector<uint8_t> Classes; // (Gen 5) each trainer's class
    std::mt19937 Random { std::random_device {}() };
    // (Emulation thread.) The frame a trainer's party, a shop's price or a catch was last asked for,
    // and whether the battle's experience is still to change.
    uint32_t TrainerFrame = 0, PriceAsked = 0, CatchAsked = 0, ThrowFrame = 0;
    static constexpr uint32_t AskFrames = 30; // (Recent: half a second, far more than a load takes)
    bool TrainerOk = false, ExpAsked = false;
};
