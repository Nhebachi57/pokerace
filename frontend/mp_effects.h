// PokeRace: the effects the relay sends (pokerace/effects.py: the end-of-episode wheel, the event
// tiles) put into the game: money and items in the save data the game keeps in memory, the
// party's state, or the console itself (speed, controls, screen, a freeze).
//
// They are applied between two frames with the emulation idle (main.cpp, before the keys go to the
// console), and those that change the game's data only on the overworld: in a battle or a menu the
// game works on copies of its own, so they wait until the player is back on the map.
// Platinum's layout (pokeplatinum): SaveData's blocks from +0x14 (src/savedata.c), TrainerInfo's
// money at +0x90, the Bag's pockets ({u16 item, u16 quantity}, src/bag.c), the Party at +0xB0, and
// each Pokemon's party part (+0x88, 0x64 bytes) encrypted with the game's PRNG seeded by its
// personality (src/pokemon.c, EncodeData).
#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <deque>
#include <random>
#include <string>
#include <vector>

#include "mp_game.h"
#include "mp_net.h"

class MpEffects
{
public:
    static bool IsConsole(const std::string& kind)
    {
        return kind == "speed" || kind == "invert" || kind == "blackout" || kind == "freeze" || kind == "lock" || kind == "fog" ||
               kind == "drunk" || kind == "lag" || kind == "flip" || kind == "night" || kind == "noheal";
    }

    // A console effect starts now. Its time is the game's playing time, in seconds as a player
    // feels them (Tick): a pause, the time between two episodes or the pause menu do not use it
    // up, and a turbo lasts as long as it says although the game runs twice as fast.
    void StartConsole(const MpEffect& e)
    {
        // (The night lasts an episode, the others a few minutes at most.)
        const int64_t ms = (int64_t)std::clamp(e.secs, 1, e.kind == "night" ? MaxNightSecs : 600) * 1000;
        if (e.kind == "speed") SpeedMs = ms;
        else if (e.kind == "drunk") DrunkMs = ms;
        else if (e.kind == "lag") LagMs = ms;
        else if (e.kind == "flip") FlipMs = ms;
        else if (e.kind == "night") NightMs = ms;
        else if (e.kind == "noheal") NoHealMs = ms;
        else if (e.kind == "invert") InvertMs = ms;
        else if (e.kind == "blackout") BlackoutMs = ms;
        else if (e.kind == "freeze") FreezeMs = ms;
        else if (e.kind == "fog") FogMs = ms;
        else if (e.kind == "parade") ParadeMs = ms; // (its Pokemon: Multiplayer, mp_parade.h)
        else if (e.kind == "lock")
        {
            LockKeys = (uint32_t)e.keys & 0x3FF;
            LockMs = ms;
        }
    }

    // The random events that change the game's rules (pokerace/episodes.py, MOD_KINDS), those this
    // game does (Multiplayer::Capabilities): each lasts its time, the whole episode or to the Mad
    // episode's next change (not kept to 10 min as the wheel's are), with its factor in hundredths
    // (the relay's "pct": 130 for x1.3) and its mode; the same kind again replaces it. MpGame's
    // hooks read them through Multiplayer::Frame.
    enum Mod { ModNoBalls, ModNoHealItems, ModWildLv, ModWildRate, ModWildSpecies, ModShinyRate, ModTrainerLv, ModExp,
               ModPrize, ModPrices, ModCatchRate, ModWeather, ModCount };
    static int ModOf(const std::string& kind)
    {
        static const char* const kinds[ModCount] = { "noballs", "nohealitems", "wildlv", "wildrate", "wildspecies", "shinyrate",
                                                     "trainerlv", "exp", "prize", "prices", "catchrate", "weather" };
        for (int m = 0; m < ModCount; m++)
            if (kind == kinds[m]) return m;
        return -1;
    }
    void StartMod(const MpEffect& e)
    {
        const int m = ModOf(e.kind);
        if (m < 0) return;
        ModState& s = Mods[m];
        s.pct = e.pct;
        // (The mode: the wild Pokemon's 1 rare, 2 of a type, 3 any; the weather's 1 rain, 2 sun,
        // 3 sand; the trainers' 1 for the Gym Leaders only. The param: the type, or one in `every`.)
        s.mode = m == ModWeather ? (e.weather == "rain" ? 1 : e.weather == "sun" ? 2 : e.weather == "sand" ? 3 : 0)
               : m == ModWildSpecies ? (e.mode == "rare" ? 1 : e.mode == "type" ? 2 : e.mode == "any" ? 3 : 0)
               : e.leaders;
        s.param = e.mode == "type" ? e.type : e.every;
        const std::string prefix = "EVENEMENT : ";
        if (!e.hud.empty()) s.name = e.hud.compare(0, prefix.size(), prefix) ? e.hud : e.hud.substr(prefix.size());
        s.ms = (int64_t)std::clamp(e.secs, 1, MaxNightSecs) * 1000;
    }
    bool ModOn(Mod m) const { return Mods[m].ms > 0; }
    // Its factor in hundredths: 100 (nothing changed) when it is not on.
    int ModPct(Mod m) const { return Mods[m].ms > 0 ? Mods[m].pct.load() : 100; }
    int ModMode(Mod m) const { return Mods[m].ms > 0 ? Mods[m].mode.load() : 0; }
    int ModParam(Mod m) const { return Mods[m].param; }

    // A data effect, on the overworld: false when it could not be done (no such item to take, no
    // save data found...).
    static bool ApplyData(const MpEffect& e, MpGame& game)
    {
        // (Where the money, the Bag and the party are: the save data's offsets in Gen 4, the
        // GameData's own in Gen 5, MpGen5.)
        const MpGen5* g5 = game.Fifth();
        const uint32_t sd = g5 ? 0 : game.SaveData();
        if (!g5 && !sd) return false;
        if (e.kind == "money")
        {
            const uint32_t money = g5 ? g5->MoneyAddr() : sd + game.Table()->money;
            if (!money) return false;
            const int64_t now = game.Read32(money);
            game.Write32(money, (uint32_t)std::clamp<int64_t>(now + e.amount, 0, MaxMoney));
            return true;
        }
        const uint32_t bag = g5 ? g5->BagAddr() : sd, party = g5 ? g5->PartyAddr() : sd + game.Table()->party;
        if (e.kind == "item")
        {
            if (!bag || !Item(game, bag, e.item, e.count)) return false;
            // (The wheel's revives are the only ones the race lets the player use: MpGame::ReviveAllowed.)
            const uint32_t left = game.RevivesLeft();
            if (e.count > 0 && MpGame::IsRevive((uint32_t)e.item) && left)
                game.Write16(left, (uint16_t)std::min(MaxStack, game.Read16(left) + e.count));
            return true;
        }
        if (e.kind == "heal" || e.kind == "halfhp" || e.kind == "poison" || e.kind == "ko" || e.kind == "sleep")
            return party && Party(game, party, e.kind, e.pid);
        if (e.kind == "shuffle") return party && Shuffle(game, party);
        if (e.kind == "shiny") // (the next wild Pokemon's personality: MpGame::EnteredMonInit)
        {
            if (e.maps.empty()) game.ShinyArmed = true;
            else game.OweShiny(e.maps); // (a Soul-Link teammate's: in that zone only)
            return true;
        }
        if (e.kind == "rare") // (the next wild Pokemon: MpGame::EnteredWildMon)
        {
            game.RareArmed = true;
            return true;
        }
        return false;
    }

    // A party Pokemon as the race page shows it, and who it is for the race's rules (its
    // personality, where it was met).
    struct Mon
    {
        int species, level, hp, maxHp, status, egg;
        uint32_t pid;
        int met;
        int look = 0; // how it looks (not sent with the party): bit 0 shiny, 1 female, 2 to 6 its form
        bool operator==(const Mon& o) const
        {
            return species == o.species && level == o.level && hp == o.hp && maxHp == o.maxHp && status == o.status && egg == o.egg &&
                   pid == o.pid && met == o.met;
        }
    };
    // The party (MpGame::PartyAddr: the battle's in a battle): false (nothing in `out`) when it
    // cannot be read now. The species is in data block A, the egg flag in block B and where it was
    // met in block D (or B for Platinum's own places), the four blocks encrypted with the checksum
    // as seed and stored in an order the personality chooses (src/pokemon.c,
    // BoxPokemon_GetDataBlock, MON_DATA_MET_LOCATION); a part the game is working on is in the clear.
    static bool Team(MpGame& game, std::vector<Mon>& out)
    {
        out.clear();
        const uint32_t party = game.PartyAddr();
        const uint32_t count = party ? game.Read32(party + 4) : 0;
        if (!party || count > 6) return false;
        for (uint32_t i = 0; i < count; i++)
        {
            Mon m;
            if (!ReadMon(game, party + 8 + i * game.MonStride(), m)) return false;
            out.push_back(m);
        }
        return true;
    }

    // One Pokemon at `mon` (a Party's), decrypted: false when it is not one (half written, or
    // nothing there).
    static bool ReadMon(MpGame& game, uint32_t mon, Mon& out)
    {
        uint8_t raw[MonSize]; // (Gen 4's size: a fifth-generation Pokemon is shorter, the rest unused)
        for (uint32_t b = 0; b < MonSize; b += 4)
        {
            const uint32_t v = game.Read32(mon + b);
            memcpy(raw + b, &v, 4);
        }
        return DecodeMon(game, raw, out);
    }
    // The same from its bytes (MonSize of them): Gen 4 and 5 lay the first 0x92 out and encrypt
    // them alike (pokebw2: include/pml/poke_party.h).
    static bool DecodeMon(MpGame& game, const uint8_t* raw, Mon& out)
    {
        const uint8_t* posA = PosA;
        const uint8_t* posB = PosB;
        const uint8_t* posD = PosD;
        uint16_t flags, checksum; // (flags bit 0: party part in the clear, bit 1: blocks)
        uint32_t pid;
        memcpy(&flags, raw + MonFlags, 2);
        memcpy(&checksum, raw + MonChecksum, 2);
        memcpy(&pid, raw, 4);
        uint8_t box[BoxSize], part[PartyPartSize];
        memcpy(box, raw + MonBox, BoxSize);
        memcpy(part, raw + MonPartyPart, PartyPartSize);
        if (!(flags & 2)) Crypt(box, checksum, BoxSize);
        if (!(flags & 1)) Crypt(part, pid, PartyPartSize);
        const int order = ((pid & 0x3E000) >> 13) % 24;
        uint16_t species, hp, maxHp, metDP, metPt;
        uint32_t ivs, status;
        memcpy(&species, box + posA[order] * BlockSize, 2);
        memcpy(&ivs, box + posB[order] * BlockSize + 0x10, 4);
        memcpy(&metPt, box + posB[order] * BlockSize + 0x1E, 2);
        memcpy(&metDP, box + posD[order] * BlockSize + 0x18, 2);
        memcpy(&status, part + PartStatus, 4);
        memcpy(&hp, part + PartHp, 2);
        memcpy(&maxHp, part + PartMaxHp, 2);
        species = (uint16_t)game.National(species);
        if (species == 0 || species > game.NationalMax()) return false; // (half written, or not a Pokemon)
        const int level = part[PartLevel];
        if (level == 0 || level > 100 || maxHp == 0 || maxHp > 999 || hp > maxHp)
        {
            // (Its party part is not one: the relay would refuse the whole party, server.py
            // PARTY_FIELDS, and drop the game for a while.)
            fprintf(stderr, "[pokerace] party: species %u at level %d, %u/%u HP, not sent (%s)\n", species, level, hp, maxHp,
                    game.Battle() ? "battle" : "overworld");
            return false;
        }
        const int met = metDP == FarawayPlace && metPt ? metPt : metDP;
        out = { species, level, hp, maxHp, (int)(status & 0xFF), (int)((ivs >> 30) & 1), pid, met };
        // How it looks, for the others' games where it follows its player: shiny by its personality
        // against its trainer's IDs (block A +4), female and its form from block B's +0x18 byte.
        uint32_t ids;
        memcpy(&ids, box + posA[order] * BlockSize + 4, 4);
        const uint8_t forms = box[posB[order] * BlockSize + 0x18];
        const bool shiny = ((ids & 0xFFFF) ^ (ids >> 16) ^ (pid & 0xFFFF) ^ (pid >> 16)) < 8;
        out.look = (shiny ? 1 : 0) | (forms & 2) | (forms >> 3) << 2;
        return true;
    }

    // A wild battle's Pokemon, for the Nuzlocke's first-encounter rule (the relay decides whether
    // it may be caught: pokerace/rules.py, Tracker.encounter): who it is, shiny or not (its
    // personality against the trainer's IDs), a roamer or not, and whether the player has a Ball
    // to catch it with. False in a battle that is no catch of the player's to make: a trainer's,
    // the catching tutorial, two wild Pokemon at once, a link, the Battle Frontier, Pal Park.
    struct Encounter
    {
        uint32_t pid = 0;
        int species = 0;
        bool shiny = false, roamer = false, balls = false;
    };
    static bool WildEncounter(MpGame& game, Encounter& e)
    {
        if (const MpGen5* g5 = game.Fifth())
        {
            // (Its Pokemon as BtlSetup_SetWildNormal was given it, kept by MpGen5; no roamer known yet.)
            uint8_t raw[MonSize] = {};
            memcpy(raw, g5->WildMon().data(), MpGen5::MonSize);
            Mon m;
            if (!g5->WildPid() || !DecodeMon(game, raw, m) || m.egg) return false;
            const uint32_t ids = g5->TrainerIds();
            e.pid = m.pid;
            e.species = m.species;
            e.shiny = ((ids & 0xFFFF) ^ (ids >> 16) ^ (m.pid >> 16) ^ (m.pid & 0xFFFF)) < 8;
            e.roamer = false;
            e.balls = g5->HasBalls();
            return true;
        }
        const uint32_t battle = game.Battle(), party = game.BattleParty(1), sd = game.SaveData();
        if (!battle || !party || !sd || !game.Read32(party + 4)) return false;
        const uint32_t type = game.Read32(battle + MpGame::BattleType);
        Mon m;
        if ((type & NotTheirCatch) || !ReadMon(game, party + 8, m) || m.egg) return false;
        const uint32_t ids = game.Read32(sd + game.Table()->trainerIds); // (the trainer ID, then the secret ID)
        e.pid = m.pid;
        e.species = m.species;
        e.shiny = ((ids & 0xFFFF) ^ (ids >> 16) ^ (m.pid >> 16) ^ (m.pid & 0xFFFF)) < 8;
        e.roamer = type & BattleRoamer;
        bool balls = type & BattleSafari; // (the Great Marsh's own Safari Balls)
        const auto& pocket = game.Table()->balls;
        for (uint32_t i = 0; i < pocket.slots && !balls; i++)
            balls = game.Read16(sd + pocket.offset + i * 4) && game.Read16(sd + pocket.offset + i * 4 + 2);
        e.balls = balls;
        return true;
    }

    // Whether the player has a Ball to throw (the Bag's Balls pocket), for the rare encounter.
    static bool HasBalls(MpGame& game)
    {
        if (const MpGen5* g5 = game.Fifth()) return g5->HasBalls();
        const uint32_t sd = game.SaveData();
        if (!sd) return false;
        const auto& pocket = game.Table()->balls;
        for (uint32_t i = 0; i < pocket.slots; i++)
            if (game.Read16(sd + pocket.offset + i * 4) && game.Read16(sd + pocket.offset + i * 4 + 2)) return true;
        return false;
    }

    // `ms` of play gone by (Multiplayer::Tick: none while the race or the pause menu holds the game).
    void Tick(int64_t ms)
    {
        for (std::atomic<int64_t>* left : Timers())
            if (*left > 0) *left = std::max<int64_t>(0, *left - ms);
        for (ModState& m : Mods)
            if (m.ms > 0) m.ms = std::max<int64_t>(0, m.ms - ms);
    }
    // Every lasting effect stopped at once: the organiser's reset or the game's finish (the relay's
    // "clear", pokerace/server.py _clear_games).
    void ClearTimed()
    {
        for (std::atomic<int64_t>* left : Timers()) *left = 0;
        for (ModState& m : Mods) m.ms = 0;
        LockKeys = 0;
    }
    std::array<std::atomic<int64_t>*, 12> Timers()
    {
        return { &SpeedMs, &InvertMs, &BlackoutMs, &FreezeMs, &LockMs, &FogMs, &DrunkMs, &LagMs, &FlipMs, &NightMs, &NoHealMs, &ParadeMs };
    }
    int SpeedFactor() const { return SpeedMs > 0 ? 2 : 1; }
    // Each emulated frame's keys (the DS's key bits, 1 pressed: 0 A, 1 B, 4 right, 5 left, 6 up,
    // 7 down): the lag's half a second late, a drunk walk's direction now and then (a step's
    // worth), locked keys let go of, and up and down, left and right swapped.
    uint32_t FilterKeys(uint32_t keys)
    {
        if (LagMs > 0)
        {
            Lagged.push_back(keys);
            keys = Lagged.size() > LagFrames ? Lagged.front() : 0;
            if (Lagged.size() > LagFrames) Lagged.pop_front();
        }
        else
            Lagged.clear();
        if (DrunkMs > 0 && !DrunkLeft && Rng() % DrunkEvery == 0)
        {
            DrunkKey = 4 + Rng() % 4;
            DrunkLeft = DrunkFrames;
        }
        if (DrunkLeft)
        {
            keys = (keys & ~0xF0u) | (1u << DrunkKey);
            DrunkLeft--;
        }
        if (LockMs > 0) keys &= ~LockKeys.load();
        if (InvertMs <= 0) return keys;
        auto swap = [&](int a, int b) {
            const uint32_t ka = (keys >> a) & 1, kb = (keys >> b) & 1;
            keys = (keys & ~((1u << a) | (1u << b))) | (ka << b) | (kb << a);
        };
        swap(4, 5);
        swap(6, 7);
        return keys;
    }
    bool Frozen() const { return FreezeMs > 0; }
    bool Blackout() const { return BlackoutMs > 0; }
    bool Foggy() const { return FogMs > 0; }
    bool Parading() const { return ParadeMs > 0; }
    bool Flipped() const { return FlipMs > 0; } // (the picture upside down: main.cpp)
    bool Night() const { return NightMs > 0; }  // (the DS clock kept at night: main.cpp)
    bool NoHealing() const { return NoHealMs > 0; } // (the scripted healing refused: MpGame::EnteredScriptHeal)

    // The timed effects under way and the time each has left, for the countdowns on screen.
    struct Timed
    {
        const char* name; // in the overlay's font: capitals, digits, a few signs
        int64_t ms;
        bool bonus;
    };
    // (A random event's words are its message's, kept by StartMod on the same thread as this is read.)
    std::array<Timed, 12 + ModCount> Running() const
    {
        const uint32_t locked = LockKeys;
        const char* lock = locked == 1 ? "BOUTON A EN PANNE" : locked == 2 ? "INTERDIT DE COURIR" : "TOUCHES BLOQUEES";
        std::array<Timed, 12 + ModCount> all { { { "TURBO X2", SpeedMs, true }, { "COMMANDES INVERSEES", InvertMs, false },
            { "ECRAN NOIR", BlackoutMs, false }, { "GELE", FreezeMs, false },
            { lock, LockMs, false }, { "BROUILLARD", FogMs, false }, { "MARCHE IVRE", DrunkMs, false },
            { "LAG", LagMs, false }, { "ECRAN A L ENVERS", FlipMs, false }, { "NUIT ETERNELLE", NightMs, false },
            { "PAS DE SOINS AU CENTRE", NoHealMs, false }, { "INVASION DE POKEMON", ParadeMs, false } } };
        for (int m = 0; m < ModCount; m++)
        {
            const int pct = Mods[m].pct, mode = Mods[m].mode;
            const bool good = ((m == ModExp || m == ModPrize || m == ModCatchRate) && pct > 100) ||
                              ((m == ModPrices || m == ModTrainerLv || m == ModWildLv) && pct < 100) || m == ModShinyRate ||
                              (m == ModWildSpecies && mode == 1);
            all[12 + m] = { Mods[m].name.c_str(), Mods[m].ms, good };
        }
        return all;
    }

    static int64_t NowMs()
    {
        using namespace std::chrono;
        return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
    }

private:
    static constexpr uint32_t MaxMoney = 999999;
    static constexpr uint32_t MonSize = 0xEC; // (a party Pokemon in every Gen 4 game; the party: MpGame's table)
    static constexpr uint32_t MonFlags = 0x04, MonChecksum = 0x06, MonBox = 0x08, BoxSize = 0x80, BlockSize = 0x20;
    static constexpr uint32_t MonPartyPart = 0x88, PartyPartSize = 0x64;
    static constexpr uint32_t PartStatus = 0x00, PartLevel = 0x04, PartHp = 0x06, PartMaxHp = 0x08;
    static constexpr uint32_t Poisoned = 1 << 3;
    static constexpr uint32_t Asleep = 3; // (the turns it sleeps, in the status's low 3 bits)
    static constexpr uint16_t FarawayPlace = 3002; // (Diamond and Pearl's met location for Platinum's own places)
    // BattleSystem's battleType bits (pokeplatinum constants/battle.h): a trainer, two foes, a
    // link, 2 vs 2, a tag partner, the Frontier, Pal Park, the catching tutorial; a roamer; the
    // Great Marsh.
    static constexpr uint32_t NotTheirCatch = 0x1 | 0x2 | 0x4 | 0x8 | 0x10 | 0x80 | 0x200 | 0x400;
    static constexpr uint32_t BattleRoamer = 0x100, BattleSafari = 0x20;
    static constexpr int MaxStack = 999;
    static constexpr int MaxNightSecs = 4 * 3600; // (also the random events', which last an episode)
    struct ModState
    {
        std::atomic<int64_t> ms { 0 };
        std::atomic<int> pct { 100 }, mode { 0 }, param { 0 };
        std::string name = "EVENEMENT"; // (its message's words: Multiplayer's ApplyEffects and Draw only)
    };
    std::array<ModState, ModCount> Mods;
    // The lag (frames late: half a second), a drunk walk's step (a chance in this many each frame,
    // the frames it lasts: a tile's walk).
    static constexpr size_t LagFrames = 30;
    static constexpr uint32_t DrunkEvery = 45;
    static constexpr int DrunkFrames = 16;
    // Where each of the box part's four blocks is, for the 24 orders a personality chooses
    // (src/pokemon.c, BoxPokemon_GetDataBlock).
    static constexpr uint8_t PosA[24] = { 0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 2, 3, 1, 1, 2, 3, 2, 3, 1, 1, 2, 3, 2, 3 };
    static constexpr uint8_t PosB[24] = { 1, 1, 2, 3, 2, 3, 0, 0, 0, 0, 0, 0, 2, 3, 1, 1, 3, 2, 2, 3, 1, 1, 3, 2 };
    static constexpr uint8_t PosD[24] = { 3, 2, 3, 2, 1, 1, 3, 2, 3, 2, 1, 1, 3, 2, 3, 2, 1, 1, 0, 0, 0, 0, 0, 0 };

    // The pocket an item goes in, for the items the effects give (pokeplatinum's fieldPocket):
    // the balls up to the Master Ball, the medicine from the Potion to the Full Restore, the
    // Revives and the Rare Candy, the Repels and the Escape Rope. (Gen 5 keeps the Balls with
    // the Repels and the Escape Rope, in its Bag's Items pocket.)
    static bool Pocket(const MpGame& game, int item, uint32_t& offset, int& slots)
    {
        if (game.Fifth())
        {
            const bool medicine = item == 17 || (item >= 23 && item <= 29) || item == 50;
            // (A Black 2 hack's Mega Stones, held items: the relay's badge gift, pokerace/megas.py.)
            const bool items = (item >= 1 && item <= 4) || (item >= 76 && item <= 79) || (game.OwnSpecies && item >= 639 && item <= 730);
            const bool tm = (item >= 328 && item <= 419) || (item >= 618 && item <= 620); // (TM01-92, TM93-95: the TM machine)
            offset = medicine ? MpGen5::BagMedicine : tm ? MpGen5::BagTms : 0;
            slots = (int)(medicine ? MpGen5::BagMedicineSlots : tm ? MpGen5::BagTmsSlots : MpGen5::BagItemsSlots);
            return medicine || items || tm;
        }
        const auto* t = game.Table();
        const auto in = [&](const auto& pocket) { offset = pocket.offset; slots = (int)pocket.slots; return pocket.slots > 0; };
        switch (item)
        {
        case 1: case 2: case 3: case 4: return in(t->balls);
        case 17: case 23: case 24: case 25: case 26: case 27: case 28: case 29: case 50: return in(t->medicine);
        case 76: case 77: case 78: case 79: return in(t->items);
        default: return item >= 328 && item <= 419 && in(t->tms); // (TM01-92: the TM machine)
        }
    }

    // Adds (count > 0) or takes away items, in the pockets from `bag` (Gen 4: the save data; Gen
    // 5: the BagSave). A pocket's slots stay together, as the game keeps them: an emptied slot is
    // closed up by moving the later ones back.
    static bool Item(MpGame& game, uint32_t bag, int item, int count)
    {
        uint32_t pocket;
        int slots;
        if (!count || !Pocket(game, item, pocket, slots)) return false;
        const uint32_t base = bag + pocket;
        int found = -1, free = -1;
        for (int i = 0; i < slots; i++)
        {
            const uint16_t id = game.Read16(base + i * 4);
            if (id == item && found < 0) found = i;
            if (id == 0 && free < 0) free = i;
        }
        if (count > 0)
        {
            if (found >= 0)
            {
                const int q = game.Read16(base + found * 4 + 2);
                game.Write16(base + found * 4 + 2, (uint16_t)std::min(MaxStack, q + count));
                return true;
            }
            if (free < 0) return false;
            game.Write16(base + free * 4, (uint16_t)item);
            game.Write16(base + free * 4 + 2, (uint16_t)std::min(MaxStack, count));
            return true;
        }
        if (found < 0) return false;
        const int left = game.Read16(base + found * 4 + 2) + count;
        if (left > 0)
        {
            game.Write16(base + found * 4 + 2, (uint16_t)left);
            return true;
        }
        for (int i = found; i + 1 < slots; i++) game.Write32(base + i * 4, game.Read32(base + (i + 1) * 4));
        game.Write32(base + (slots - 1) * 4, 0);
        return true;
    }

    // The party part of each Pokemon of the Party at `party` (for "ko", only the one with
    // personality `only`): decrypted, changed, encrypted again (the box part's checksum does not
    // cover it). A Pokemon the game is decoding right now (its flags set) is left alone. (The party
    // part runs to the Pokemon's end: 0x64 bytes in Gen 4, 0x54 in Gen 5, never into the next.)
    static bool Party(MpGame& game, uint32_t party, const std::string& kind, uint32_t only)
    {
        const uint32_t count = game.Read32(party + 4), stride = game.MonStride(), size = stride - MonPartyPart;
        if (count == 0 || count > 6) return false;
        bool any = false;
        for (uint32_t i = 0; i < count; i++)
        {
            const uint32_t mon = party + 8 + i * stride;
            if (game.Read16(mon + MonFlags) & 3) continue;
            const uint32_t pid = game.Read32(mon);
            if (kind == "ko" && pid != only) continue;
            uint8_t part[PartyPartSize];
            for (uint32_t b = 0; b < size; b += 4)
            {
                const uint32_t v = game.Read32(mon + MonPartyPart + b);
                memcpy(part + b, &v, 4);
            }
            Crypt(part, pid, size);
            uint16_t hp, maxHp;
            uint32_t status;
            memcpy(&hp, part + PartHp, 2);
            memcpy(&maxHp, part + PartMaxHp, 2);
            memcpy(&status, part + PartStatus, 4);
            if (maxHp == 0) continue; // (an egg)
            if (kind == "sleep")
            {
                if (hp == 0 || status != 0) continue; // (the first that can fall asleep)
                status = Asleep;
            }
            else if (kind == "heal")
            {
                hp = maxHp;
                status = 0;
            }
            else if (kind == "halfhp" && hp > 1)
                hp = (uint16_t)std::max(1, hp / 2);
            else if (kind == "poison" && hp > 0 && status == 0)
                status = Poisoned;
            else if (kind == "ko")
                hp = 0, status = 0;
            memcpy(part + PartHp, &hp, 2);
            memcpy(part + PartStatus, &status, 4);
            Crypt(part, pid, size);
            for (uint32_t b = 0; b < size; b += 4)
            {
                uint32_t v;
                memcpy(&v, part + b, 4);
                game.Write32(mon + MonPartyPart + b, v);
            }
            any = true;
            if (kind == "sleep") break;
        }
        return any;
    }

    // The party in another order: whole Pokemon (MonSize bytes each, encrypted as they are) moved
    // round, never back in the same order. Not while the game is decoding one of them.
    static bool Shuffle(MpGame& game, uint32_t party)
    {
        const uint32_t count = game.Read32(party + 4), words = game.MonStride() / 4;
        if (count < 2 || count > 6) return false;
        std::array<std::array<uint32_t, MonSize / 4>, 6> mons;
        for (uint32_t i = 0; i < count; i++)
        {
            const uint32_t mon = party + 8 + i * words * 4;
            if (game.Read16(mon + MonFlags) & 3) return false;
            for (uint32_t w = 0; w < words; w++) mons[i][w] = game.Read32(mon + w * 4);
        }
        std::array<uint32_t, 6> order = { 0, 1, 2, 3, 4, 5 };
        std::mt19937 rng(std::random_device {}());
        do std::shuffle(order.begin(), order.begin() + count, rng);
        while (std::is_sorted(order.begin(), order.begin() + count));
        for (uint32_t i = 0; i < count; i++)
            for (uint32_t w = 0; w < words; w++) game.Write32(party + 8 + (i * words + w) * 4, mons[order[i]][w]);
        return true;
    }

    // The game's PRNG over the data's halfwords: the same call encrypts and decrypts.
    static void Crypt(uint8_t* data, uint32_t seed, uint32_t size = PartyPartSize)
    {
        for (uint32_t i = 0; i < size; i += 2)
        {
            seed = seed * 0x41C64E6D + 0x6073;
            uint16_t v;
            memcpy(&v, data + i, 2);
            v ^= (uint16_t)(seed >> 16);
            memcpy(data + i, &v, 2);
        }
    }

    // The playing time each has left (atomics: the emulation's thread asks for the speed).
    std::atomic<int64_t> SpeedMs { 0 }, InvertMs { 0 }, BlackoutMs { 0 }, FreezeMs { 0 }, LockMs { 0 }, FogMs { 0 };
    std::atomic<int64_t> DrunkMs { 0 }, LagMs { 0 }, FlipMs { 0 }, NightMs { 0 }, NoHealMs { 0 }, ParadeMs { 0 };
    std::atomic<uint32_t> LockKeys { 0 };
    // (FilterKeys's own, on the main loop's thread: the keys waiting out the lag, a drunk step.)
    std::deque<uint32_t> Lagged;
    int DrunkKey = 4, DrunkLeft = 0;
    std::mt19937 Rng { std::random_device {}() };
};
