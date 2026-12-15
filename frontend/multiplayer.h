// PokeRace: the other players on the overworld. This player's place is read from the game
// (mp_game.h), shared through the relay (mp_net.h, pokerace/server.py), and the others are drawn
// where they stand on the same map, over the game's picture.
//
// It is on when a pokerace.cfg sits beside the settings file:
//
//     server=192.168.1.20:4747
//     room=RACE1
//     name=SACHA
//     password=the relay's own, when it was started with one
//
// SSR_MP_SERVER, SSR_MP_ROOM, SSR_MP_NAME and SSR_MP_PASSWORD take the place of its lines (for
// test runs).
#pragma once
#include <algorithm>
#include "basegame.h"
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <fstream>
#include <iterator>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "launcher.h" // (Launcher::Wrap)
#include "merged.h"
#include "mp_effects.h"
#include "mp_game.h"
#include "mp_net.h"
#include "mp_parade.h"
#include "mp_rules.h"
#include "mp_give.h"
#include "mp_palpad.h"
#include "mp_sprites.h"
#include "mp_wifi.h"
#include "ui.h"

class Multiplayer
{
public:
    bool on = false;

    // configPath: the settings file (pokerace.cfg is looked for beside it).
    void Init(const std::string& configPath, const std::string& romPath, FuncWatch* fw, std::vector<std::string>& names,
              melonDS::NDS& nds)
    {
        if (on || Tried) return;
        Tried = true;
        const size_t slash = configPath.find_last_of("/\\");
        Config cfg;
        if (!LoadConfig((slash == std::string::npos ? std::string(".") : configPath.substr(0, slash)) + "/pokerace.cfg", cfg))
            return;
        char code[5] = {};
        if (FILE* f = fopen(romPath.c_str(), "rb"))
        {
            if (fseek(f, 0x0C, SEEK_SET) != 0 || fread(code, 1, 4, f) != 4) code[0] = 0;
            fclose(f);
        }
        Game.OwnSpecies = OwnSpeciesOrder(code);
        ToBaseGameCode(code);
        Rules.Init(code, fw, names, Game); // (first: the wheel's rare and shiny, on the same functions, come after)
        Give.Init(code, fw, names, Game);  // (first too: back from its gift, the teleport's hooks see the game's registers)
        Game.Init(code, fw, names, nds);
        PalPad.Init(code, fw, Game);
        if (!Game.on)
        {
            fprintf(stderr, "[pokerace] %s: this game is not supported yet\n", code);
            return;
        }
        Code = code;
        Pair = MpGame::Family(Code);
        // (A fifth-generation game's zone headers, for the Teleport malus: where Fly is allowed.)
        std::vector<uint8_t> zoneNarc, zones;
        if (Game.Fifth() && MpSprites::RomFile(romPath, "a/0/1/2", zoneNarc) && MpSprites::NarcMember(zoneNarc, 0, zones))
            Game.SetGen5Zones(zones);
        Rules.LoadRom(romPath); // (the species' types, the trainers' classes)
        // (The other players drawn as the game draws its own: its trainers, from the ROM, where its
        // table says they are.)
        const auto* table = Game.Table();
        const MpGen5* fifth = Game.Fifth();
        HaveSprites = table ? table->sprites && Sprites.Load(romPath, table->sprites, table->spriteBoy, table->spriteGirl, table->spriteRides)
                            : fifth && Sprites.LoadGen5(romPath, fifth->game->modelTable, fifth->game->models, fifth->game->hero,
                                                        fifth->game->heroine);
        fprintf(stderr, "[pokerace] the other players: %s\n", HaveSprites ? "the trainers' sprites from the ROM" : "coloured figures");
        // (HeartGold and SoulSilver: each one's first Pokemon walking behind them, as the games do.)
        HaveFollowers = HaveSprites && table && Pair == "IPK" && Sprites.LoadFollowers(romPath, table->sprites);
        // (Black 2 and White 2: HeartGold's walking Pokemon, when its ROM is beside this one.)
        if (fifth && Pair == "IRE")
        {
            // (And all of them, Unova's too, from a ROM made with the "Following Black & White 2" patch.)
            // (Boundless Black 2: its own, every species to the ninth generation, read from it.)
            const bool hack = HaveSprites && Game.OwnSpecies && Sprites.LoadHackFollowers(romPath);
            const bool hgss = HaveSprites && !hack && Sprites.LoadFollowersBeside(romPath);
            const bool patch = HaveSprites && !hack && Sprites.LoadPatchFollowersBeside(romPath);
            HaveFollowers = hack || hgss || patch;
            // (The hack walks the player's own already: drawing ours too would make two.)
            OwnFollower = HaveFollowers && !Game.OwnSpecies;
            fprintf(stderr, "[pokerace] walking Pokemon: %s%s%s%s\n", hack ? "the hack's own (all species)" : "", hgss ? "HeartGold's or SoulSilver's" : "",
                    hgss && patch ? " and " : "", patch ? "the Following patch's (all 649)" : hgss ? " (species 1 to 493)" : hack ? "" : "none");
        }
        // (The Pokemon invasion's, a first set read now: the malus is offered only if they can be.
        // The fifth generation has no table here: its battle sprites are in a/0/0/4 in its four games.)
        RomPath = romPath;
        ParadeGen5 = !table && Code.compare(0, 2, "IR") == 0;
        ParadeArchive = table ? table->battleSprites : ParadeGen5 ? "a/0/0/4" : nullptr;
        HaveParade = ParadeArchive && Parade.Load(romPath, ParadeArchive, ParadeGen5);
        fprintf(stderr, "[pokerace] the Pokemon invasion: %s\n", HaveParade ? "battle sprites from the ROM" : "not in this game");
        Link.Start(cfg.host, cfg.port, cfg.room, cfg.name, Code, cfg.password);
        fprintf(stderr, "[pokerace] %s in room %s on %s:%d\n", cfg.name.c_str(), cfg.room.c_str(), cfg.host.c_str(), cfg.port);
        on = true;
        Game.BlockRevives = true; // (the race's rule: the wheel's revives only, MpGame::ReviveAllowed)
    }

    // After each emulated frame (`shown`: the one the screen shows, the last of fast forward's):
    // where this player is now, for the link to send. (With SSR_PIPELINE the emulation has a
    // thread of its own, hence the lock: Draw reads the same.)
    void Frame(bool shown)
    {
        if (!on) return;
        MpState s;
        MpCamera cam;
        const bool field = Game.Read(s, cam);
        // The outdoors' grid, for the race page's map: once per connection to the relay, the
        // first time the player is outside.
        const int session = Link.SessionCount();
        if (field && s.mx == 0 && session && session != MatrixSession)
        {
            int w, h;
            std::vector<uint16_t> cells;
            if (Game.ReadMatrix(w, h, cells))
            {
                std::string line = "{\"t\":\"matrix\",\"mx\":0,\"w\":" + std::to_string(w) + ",\"h\":" + std::to_string(h) + ",\"cells\":[";
                for (size_t i = 0; i < cells.size(); i++) line += (i ? "," : "") + std::to_string(cells[i]);
                Link.Send(line + "]}\n");
                MatrixSession = session;
            }
        }
        // What this game can do of the wheel's effects, once per connection (the relay offers it
        // only those: server.py, "caps").
        if (session && session != CapsSession)
        {
            Link.Send(Capabilities());
            CapsSession = session;
        }
        // (Its ROM's TMs, for the race's TM machine on the player page: pokerace/tms.py.)
        if (field && session && session != TmSession)
        {
            std::vector<uint16_t> tms;
            if (Game.ReadTmMoves(tms))
            {
                std::string line = "{\"t\":\"tms\",\"moves\":[";
                for (size_t i = 0; i < tms.size(); i++) line += (i ? "," : "") + std::to_string(tms[i]);
                Link.Send(line + "]}\n");
                fprintf(stderr, "[pokerace] tms: the ROM's %d TM moves sent (TM01: move %d)\n", (int)tms.size(), tms[0]);
            }
            TmSession = session;
        }
        // (Black 2, White 2: the Pal Pad filled with the others' friend codes, the Wi-Fi profile kept.)
        if (field && PalPad.Can()) PalPad.Frame(Link, session);
        // What the Wi-Fi Club saw (mp_give.h): the player's "no" to its connection, a battle won or
        // lost there; the relay keeps it for its duel only (server.py, club_report).
        if (session)
            switch (Give.TakeNews())
            {
            case MpGive::NEWS_REFUSED: Link.Send("{\"t\":\"club\",\"refused\":1}\n"); break;
            case MpGive::NEWS_WON: Link.Send("{\"t\":\"club\",\"won\":1}\n"); break;
            case MpGive::NEWS_LOST: Link.Send("{\"t\":\"club\",\"won\":0}\n"); break;
            }
        // One of the wheel's revives used (MpGame::ReviveAllowed), said at once, before the party it
        // brings round: in a Nuzlocke the relay then lets the dead Pokemon live again (server.py).
        // (A fifth-generation battle gives its party back only as it ends, and its menus are not the
        // field: its revive is said once the field is back, so the relay's minute starts then, and
        // the party, which its party screen changes at once, is held till then.)
        const bool hold = Game.Fifth() && !field && Game.ReviveUsed;
        if (session && !hold && Game.ReviveUsed.exchange(false)) Link.Send("{\"t\":\"revived\"}\n");
        // The party, for the race page: when it changes (in a battle, at each hit), and again on a
        // new connection. (Read twice a second at most: it decrypts all six.) Held too while one
        // of the wheel's revives is allowed but not yet out of the Bag: a battle heals with it first.
        if (session && !hold && !Game.RevivePending() && ++TeamFrames >= 30)
        {
            TeamFrames = 0;
            std::vector<MpEffects::Mon> team;
            const bool read = MpEffects::Team(Game, team);
            // Its first Pokemon, who follows it in the others' HeartGold and SoulSilver (not an egg,
            // not fainted: the games put those back in their Ball).
            if (read)
            {
                const MpEffects::Mon* m = team.empty() ? nullptr : &team[0];
                Lead = m && !m->egg && m->hp > 0 ? m->species | (m->look & 1) << 11 | (m->look >> 1 & 1) << 12 | (m->look >> 2) << 13 : 0;
            }
            if (read && (team != LastTeam || session != TeamSession))
            {
                std::string line = "{\"t\":\"party\",\"mons\":[";
                for (size_t i = 0; i < team.size(); i++)
                {
                    const MpEffects::Mon& m = team[i];
                    line += (i ? ",[" : "[") + std::to_string(m.species) + "," + std::to_string(m.level) + "," + std::to_string(m.hp) +
                            "," + std::to_string(m.maxHp) + "," + std::to_string(m.status) + "," + std::to_string(m.egg) + "," +
                            std::to_string(m.pid) + "," + std::to_string(m.met) + "," + std::to_string(m.look & 1) + "]"; // (shiny: a gift's clause)
                }
                Link.Send(line + "]}\n");
                LastTeam = team;
                TeamSession = session;
            }
        }
        // Where the wheel's rare encounter may come: a catch possible here (the relay's word) with a
        // Ball to throw (MpGame::EnteredWildMon).
        Game.HasBalls = MpEffects::HasBalls(Game);
        Game.CanCatch = Link.CatchHere() && Game.HasBalls;
        Game.NoHeal = Fx.NoHealing(); // (the wheel's malus: MpGame::EnteredScriptHeal)
        Game.NoBalls = Fx.ModOn(MpEffects::ModNoBalls); // (the random events': MpGame::EnteredBag, EnteredGen5Balls)
        // (MpGame::ItemAllowed and the held berries; never in a duel, whose two games play one battle.)
        Game.NoHealItems = Fx.ModOn(MpEffects::ModNoHealItems) && Link.Race().state != "duel";
        Rules.WildLv = Fx.ModPct(MpEffects::ModWildLv); // (the rest of them: mp_rules.h)
        Rules.WildRate = Fx.ModPct(MpEffects::ModWildRate);
        Rules.WildMode = Fx.ModMode(MpEffects::ModWildSpecies);
        Rules.WildParam = Fx.ModParam(MpEffects::ModWildSpecies);
        Rules.ShinyEvery = Fx.ModOn(MpEffects::ModShinyRate) ? Fx.ModParam(MpEffects::ModShinyRate) : 0;
        Rules.TrainerLv = Fx.ModPct(MpEffects::ModTrainerLv);
        Rules.LeadersOnly = Fx.ModMode(MpEffects::ModTrainerLv);
        Rules.Exp = Fx.ModPct(MpEffects::ModExp);
        Rules.Prize = Fx.ModPct(MpEffects::ModPrize);
        Rules.Prices = Fx.ModPct(MpEffects::ModPrices);
        Rules.Catch = Fx.ModPct(MpEffects::ModCatchRate);
        Rules.Weather = Fx.ModMode(MpEffects::ModWeather);
        // A wild battle begun, once, for the Nuzlocke's first-encounter rule: the relay answers
        // whether its Pokemon may be caught (ApplyEffects, "nocatch"), where the player was last.
        const uint32_t foe = Game.EnemyPid();
        MpEffects::Encounter enc;
        bool wild = false;
        if (session && foe && foe != EncounterPid && MpEffects::WildEncounter(Game, enc))
        {
            EncounterPid = enc.pid;
            wild = true;
            int map;
            {
                std::lock_guard<std::mutex> lock(Mutex);
                map = Self.map;
            }
            const bool fished = Game.Fished(); // (the bingo's fishing)
            const bool rolled = Game.Rolled(); // (the grass's, not a script's: the static clause)
            Link.Send("{\"t\":\"encounter\",\"pid\":" + std::to_string(enc.pid) + ",\"species\":" + std::to_string(enc.species) +
                      ",\"map\":" + std::to_string(map) + ",\"shiny\":" + (enc.shiny ? "1" : "0") + ",\"roamer\":" +
                      (enc.roamer ? "1" : "0") + ",\"balls\":" + (enc.balls ? "1" : "0") + ",\"fish\":" + (fished ? "1" : "0") +
                      ",\"rolled\":" + (rolled ? "1" : "0") + "}\n");
            fprintf(stderr, "[pokerace] wild battle: species %d (%08X) on map %d%s%s%s%s\n", enc.species, enc.pid, map,
                    enc.shiny ? ", shiny" : "", enc.balls ? "" : ", no Ball yet", fished ? ", fished" : "", rolled ? ", rolled" : ", scripted");
        }
        FollowBattle(field, session, Game.TrainerMet.exchange(false), wild);
        // (A healing item used, for the bingo's "no potion all episode": kept till the relay hears it.)
        if (session && Game.HealsUsed.exchange(0) > 0) Link.Send("{\"t\":\"potion\"}\n");
        std::lock_guard<std::mutex> lock(Mutex);
        Cam = cam;
        if (field)
        {
            Self = s;
            Self.lead = Lead;
            HaveSelf = true;
            Game.MapNow = s.map; // (an owed shiny's zone: MpGame::ShinyWanted)
        }
        else
            Self.field = 0; // (the last place is kept: the others see a player in a battle or a menu there)
        if (HaveSelf) Link.SetState(Self, shown);
    }

    // Whether the race holds the game (the organiser paused it, or the episode is over): the
    // emulation then stops as it does for the pause menu (main.cpp).
    bool Holding()
    {
        if (!on) return false;
        return Fx.Frozen() || RaceHolds();
    }

    // While a freeze alone holds the game (main.cpp), its effects still come, the emulation idle as
    // ApplyEffects needs: a freeze sent again before it ends (the Soul-Link's leash, every few
    // seconds) goes on without the game running a frame in between.
    void ApplyWhileFrozen()
    {
        if (on && Fx.Frozen() && !RaceHolds()) ApplyEffects();
    }

    // Every turn of the main loop, before the pause is decided (main.cpp): the timed effects' time
    // goes by only while the game is played, so one that comes in a pause or between two episodes
    // starts when the game does, and none runs out in the pause menu. (A freeze's own goes by
    // while it holds the game.) At most a quarter of a second a turn: a window being dragged
    // stops the loop, not the game's time.
    void Tick(bool menuOpen)
    {
        const int64_t now = MpEffects::NowMs();
        const int64_t ms = LastTickMs ? std::clamp<int64_t>(now - LastTickMs, 0, 250) : 0;
        LastTickMs = now;
        if (!on || menuOpen || RaceHolds()) return;
        const auto before = Fx.Running();
        Fx.Tick(ms);
        if (Fx.Parading()) Parade.Tick(ms);
        const auto after = Fx.Running();
        for (size_t i = 0; i < before.size(); i++)
            if (before[i].ms > 0 && after[i].ms <= 0) fprintf(stderr, "[pokerace] %s: over\n", before[i].name);
    }

    // Between frames, the emulation idle (main.cpp): the effects the relay sent. Those on the
    // console start at once; those on the game's data wait for the overworld.
    void ApplyEffects()
    {
        if (!on) return;
        // (What the game itself refused or did, and why: shown even by a countdown of the same words.)
        const auto say = [this](const char* toast, const char* hint) { Say(toast, hint, 6000, false); };
        if (Game.BagRefused.exchange(false)) // (the Bag's own words say the Pokemon is out of sight: these say why)
            say("NUZLOCKE : PAS DE CAPTURE ICI", "TA 1RE RENCONTRE ICI EST PASSEE");
        if (Game.HealRefused.exchange(false)) // (the nurse spoke as ever: these say why the team is not healed)
            say("MALUS : PAS DE SOINS AU CENTRE", "TON EQUIPE N A PAS ETE SOIGNEE");
        if (Game.BallsBanned.exchange(false)) // (the random event's: the Bag's words say the Pokemon is out of sight)
            say("EVENEMENT : CAPTURES INTERDITES", "PAS DE BALL DE TOUT L EPISODE");
        if (Game.HealItemRefused.exchange(false)) // (the game's own words say it would have no effect: these say why)
            say("EVENEMENT : PHARMACIE FERMEE", "NI POTION NI BAIE EN COMBAT");
        if (Game.ShinyDone.exchange(false)) // (the wheel's shiny, as the battle starts)
            say("BONUS : POKEMON SHINY !", "A TOI DE L ATTRAPER");
        if (Game.RareDone.exchange(false)) // (the wheel's rare encounter, as the battle starts)
            say("BONUS : RENCONTRE RARE !", "UN POKEMON RARE APPARAIT");
        if (Game.ReviveRefused.exchange(false)) // (the game's own words say it would have no effect: these say why)
            say("RAPPELS INTERDITS PENDANT LA COURSE", "SEULS CEUX DE LA ROUE MARCHENT");
        MpEffect e;
        while (Link.PopEffect(e)) Waiting.push_back(e);
        bool field;
        {
            std::lock_guard<std::mutex> lock(Mutex);
            field = HaveSelf && Self.field;
        }
        for (auto it = Waiting.begin(); it != Waiting.end();)
        {
            bool ok, shown = true;
            if (!it->rares.empty()) MpGame::SetRares(it->rares, Game.SpeciesMax()); // (the organiser's, for this game)
            if (MpEffects::IsConsole(it->kind))
            {
                Fx.StartConsole(*it);
                ok = true;
            }
            else if (MpEffects::ModOf(it->kind) >= 0) // (a random event's new rule, in a battle or a menu too)
            {
                Fx.StartMod(*it);
                ok = true;
            }
            else if (it->kind == "note") // (the relay's own, who sees whom: the game only says so)
                ok = true;
            else if (it->kind == "clear") // (the organiser's reset or the game's finish: all of it stopped)
            {
                Fx.ClearTimed();
                Game.RareArmed = false;
                Game.ShinyArmed = false;
                Game.ClearOwedShiny();
                ok = true;
            }
            else if (it->kind == "nocatch") // (the Nuzlocke: this wild Pokemon's Balls refused, MpGame::EnteredBag)
            {
                Game.NoCatchPid = it->pid;
                ok = true;
            }
            else if (it->kind == "parade") // (in a battle or a menu too; other Pokemon each time: mp_parade.h)
            {
                ok = HaveParade && Parade.Load(RomPath, ParadeArchive, ParadeGen5);
                if (ok) Fx.StartConsole(*it);
            }
            else if (it->kind == "givemon" && field) // (the game's own gift, from the player's next free frame: mp_give.h)
            {
                if (!Give.Give(Game.Own(it->species), it->level, ok))
                {
                    ++it;
                    continue;
                }
            }
            else if (it->kind == "club" && field) // (a duel's: the game's own Wi-Fi Club, from the player's next free frame: mp_give.h)
            {
                if (!Give.Club(ok))
                {
                    ++it;
                    continue;
                }
            }
            else if (it->kind == "teleport" && field) // (the game's own warp, from the player's next free frame: MpGame::EnteredMove)
            {
                if (!Game.Teleport(ok))
                {
                    ++it;
                    continue;
                }
            }
            else if (field)
            {
                // (A K.O. for a Pokemon knocked out already, as the Nuzlocke's after the Soul-Link's
                // when the party was sent in between: the first one's words stay on the screen.)
                std::vector<MpEffects::Mon> team;
                shown = it->kind != "ko" || !MpEffects::Team(Game, team) ||
                        std::none_of(team.begin(), team.end(), [&](const MpEffects::Mon& m) { return m.pid == it->pid && m.hp == 0; });
                ok = MpEffects::ApplyData(*it, Game);
            }
            else
            {
                ++it;
                continue;
            }
            fprintf(stderr, "[pokerace] effect %d %s: %s\n", it->id, it->kind.c_str(), ok ? "done" : "not possible");
            Link.Send("{\"t\":\"effect_done\",\"id\":" + std::to_string(it->id) + ",\"ok\":" + (ok ? "1" : "0") +
                      ",\"hud\":\"" + it->hud + "\"}\n");
            if (ok)
                AutoDirty = AutoDirty || it->kind != "note";
            // (An effect sent again with no words, a random event's lasting all of its episode:
            // pokerace/episodes.py, REFRESHED_KINDS. It leaves the message on screen as it is.)
            if (ok && shown && !it->hud.empty())
                Say(it->hud, it->hint, it->hint.empty() && it->src.empty() ? 5000 : 7000, true, it->src);
            it = Waiting.erase(it);
        }
    }
    // A message for the column at the left: the same words again only moved to the end, the expired
    // ones dropped, and the oldest beyond MaxToasts.
    void Say(const std::string& text, const std::string& hint, uint32_t ms, bool relay, const std::string& src = "")
    {
        const uint32_t now = MpLink::NowMs();
        Toasts.erase(std::remove_if(Toasts.begin(), Toasts.end(), [&](const Note& n)
                                    { return n.text == text || (int32_t)(n.until - now) <= 0; }),
                     Toasts.end());
        Toasts.push_back({text, hint, now + ms, relay, src});
        if (Toasts.size() > MaxToasts) Toasts.erase(Toasts.begin());
    }
    // The mutator's locks (rules.py "locks"), in a race: no fast forward and no save states
    // (main.cpp), the Turbo bonus the only speed-up.
    bool LocksEmulator()
    {
        if (!on) return false;
        const MpRace r = Link.Race();
        return r.known && r.locked && r.state != "idle";
    }
    static constexpr const char* LockedText = "BLOQUE PENDANT LA COURSE";

    // The mutator's same time for all: the organiser's local time now, in seconds as if it were
    // UTC (0: each game keeps its own). main.cpp sets the DS clock to it.
    int64_t RaceClock()
    {
        if (!on) return 0;
        const MpRace r = Link.Race();
        return r.known && r.clock ? r.clock + (int64_t)((MpLink::NowMs() - r.heardMs) / 1000) : 0;
    }

    // The race's auto-save, a snapshot main.cpp writes and reads as it does F5's: every 10 s
    // of a race with the locks on and right after each effect, so a game started again
    // (after a crash, or closed to undo a malus) goes on from there by itself. A file beside it
    // says which race it is (the relay's number): another race's is never loaded.
    enum class AutoSave { None, Write, Load };
    AutoSave AutoSaveStep(const std::string& path)
    {
        if (!on) return AutoSave::None;
        const MpRace r = Link.Race();
        if (!r.known || !r.locked || r.state == "idle" || !r.run) return AutoSave::None;
        const uint32_t now = MpLink::NowMs();
        if (!AutoChecked)
        {
            AutoChecked = true;
            AutoSavedMs = now;
            int run = 0;
            std::ifstream(path + ".txt") >> run;
            if (run == r.run) return AutoSave::Load;
        }
        if (RaceHolds()) return AutoSave::None; // (nothing moves)
        if (Game.Warping) return AutoSave::None; // (the teleport's warp not yet made Teleport's: MpGame::EnteredJump)
        return AutoDirty || now - AutoSavedMs >= AutoSaveMs ? AutoSave::Write : AutoSave::None;
    }
    // When the snapshot is taken (main.cpp writes its file on a thread of its own: an effect
    // heard meanwhile gets the next one), then when that write is done or not (one that failed
    // is tried again at the next, not the next frame).
    void AutoSaving()
    {
        AutoDirty = false;
        AutoSavedMs = MpLink::NowMs();
    }
    void AutoSaved(const std::string& path, bool ok)
    {
        if (ok)
        {
            std::ofstream(path + ".txt") << Link.Race().run << "\n";
            fprintf(stderr, "[pokerace] auto-save written\n");
        }
        else
            fprintf(stderr, "[pokerace] the auto-save %s could not be written\n", path.c_str());
    }

    uint32_t FilterKeys(uint32_t keys) { return on ? Fx.FilterKeys(keys) : keys; }
    // The wheel's effects this game can do, for the relay: the console's own (speed, controls,
    // screen, the DS clock) in every DS game, and those on its data or its code where its table in
    // mp_game.h knows where they are. A game added there gets the rest as its table fills up. With
    // them, what else it does ("has": MpGame::Has, and the console's Wi-Fi for the duels), so the
    // relay's pages offer only that.
    // The bingo's battles (pokerace/bingo.py): one begun (a trainer's party made, a new wild Pokemon
    // met) is followed till the field is back after its screen, then said once: won (a trainer's
    // prize paid, a wild one given experience), whether a Pokemon of the party lost HP (its damage,
    // max HP less HP, grew: a level gained keeps it) and the first one able to fight, an item used,
    // the Balls thrown. (Gen 5 writes its party back only as the battle ends: hence the field.)
    // shortcut: a held berry or Leftovers healing it all back counts as no HP lost; fine for a bingo.
    void FollowBattle(bool field, int session, bool trainer, bool wild)
    {
        if ((!Fight.on || !Fight.seen) && session && (trainer || wild)) // (one never seen: this one instead)
        {
            Fight = Fought();
            Fight.on = true;
            Fight.trainer = trainer;
            Fight.balls = Game.BallsThrown;
            Fight.read = MpEffects::Team(Game, Fight.team);
            Game.TrainerWon = Game.FoeBeaten = Game.BattleItemUsed = false;
            return;
        }
        if (!Fight.on) return;
        // (A trainer's party is made with the field still up, and a wild battle's first fade leaves
        // the field for a frame or two: its screen only once the field is gone for BattleFrames.)
        Fight.away = field ? 0 : Fight.away + 1;
        Fight.seen = Fight.seen || Fight.away >= BattleFrames;
        if (!Fight.seen || !field) return;
        Fight.on = false;
        std::vector<MpEffects::Mon> team;
        if (!session || !MpEffects::Team(Game, team)) return;
        const auto first = std::find_if(Fight.team.begin(), Fight.team.end(), [](const MpEffects::Mon& m) { return !m.egg && m.hp > 0; });
        bool hurt = !Fight.read, leadHurt = !Fight.read; // (the party not read as it began: not clean)
        for (const MpEffects::Mon& was : Fight.team)
            for (const MpEffects::Mon& now : team)
                if (now.pid == was.pid && now.maxHp - now.hp > was.maxHp - was.hp)
                {
                    hurt = true;
                    leadHurt = leadHurt || (first != Fight.team.end() && was.pid == first->pid);
                }
        const bool won = Fight.trainer ? Game.TrainerWon : Game.FoeBeaten, item = Game.BattleItemUsed;
        const int balls = std::clamp(Game.BallsThrown - Fight.balls, 0, 99);
        const auto bit = [](bool b) { return b ? "1" : "0"; };
        Link.Send(std::string("{\"t\":\"battle\",\"trainer\":") + bit(Fight.trainer) + ",\"won\":" + bit(won) + ",\"hurt\":" + bit(hurt) +
                  ",\"lead\":" + bit(leadHurt) + ",\"item\":" + bit(item) + ",\"balls\":" + std::to_string(balls) + "}\n");
        fprintf(stderr, "[pokerace] bingo: a %s battle over, %s%s%s%s, %d Ball(s) thrown\n", Fight.trainer ? "trainer" : "wild",
                won ? "won" : "not won", hurt ? ", HP lost" : ", no HP lost", leadHurt ? " (the first one too)" : "",
                item ? ", an item used" : "", balls);
    }

    std::string Capabilities() const
    {
        // ("compass", "now" and "ping": not effects, the relay's lines drawn: DrawCompass, DrawNow, DrawPings.)
        std::string kinds = "\"speed\",\"invert\",\"blackout\",\"freeze\",\"lock\",\"fog\",\"drunk\",\"lag\",\"flip\",\"night\",\"clear\",\"compass\",\"now\",\"ping\"";
        if (Game.KnowsSaveData()) kinds += ",\"money\",\"item\",\"heal\",\"halfhp\",\"poison\",\"sleep\",\"shuffle\"";
        if (Game.CanTeleport) kinds += ",\"teleport\"";
        if (Give.CanClub()) kinds += ",\"club\"";
        if (Game.KnowsSaveData() && (Game.Fifth() || Game.Table()->tms.slots)) kinds += ",\"tm\""; // (the TM machine: its ROM's TMs in the Bag's TM pocket, ReadTmMoves)
        if (PalPad.Can()) kinds += ",\"palpad\""; // (not an effect: the relay's friend codes, mp_palpad.h)
        if (Game.CanRefuseHealing()) kinds += ",\"noheal\"";
        if (Game.KnowsWildMons()) kinds += ",\"rare\"";
        if (Game.KnowsShiny()) kinds += ",\"shiny\",\"zoneshiny\""; // (zoneshiny: one owed in a zone only, "maps")
        if (HaveParade) kinds += ",\"parade\"";
        // (The random events that change the rules: pokerace/episodes.py, MOD_KINDS.)
        if (Game.CanRefuseBalls()) kinds += ",\"noballs\"";
        if (Game.CanRefuseHealItems()) kinds += ",\"nohealitems\"";
        kinds += Rules.Kinds();
        if (Give.Can()) kinds += ",\"givemon\""; // (the streak's legend: mp_give.h)
        std::string has = Game.Has();
        if (MpWifi::On()) has += has.empty() ? "\"wifi\"" : ",\"wifi\"";
        const std::string bingo = Rules.Bingo() + Game.Bingo(); // (each `,"what"`: FollowBattle's and the rest)
        has += has.empty() && !bingo.empty() ? bingo.substr(1) : bingo;
        // (A Black 2 hack's later Pokemon, by national number: the relay's eggs and legends, games.py.)
        const std::string species = Game.OwnSpecies ? ",\"species\":" + std::to_string(Game.NationalMax()) : "";
        return "{\"t\":\"caps\",\"kinds\":[" + kinds + "],\"has\":[" + has + "]" + species + "}\n";
    }
    // The picture upside down (main.cpp turns it and the mouse round), and the DS clock kept at
    // night (main.cpp, KeepNight): the wheel's maluses.
    bool Flipped() const { return on && Fx.Flipped(); }
    bool Night() const { return on && Fx.Night(); }
    // The music's settings (main.cpp: FAST FORWARD MUSIC, MUSIC VOLUME, the music off), which the
    // player's page can change through the relay ("music", server.py): told to the relay when they
    // change and on each connection, so the page shows them. True when the page changed them.
    // With the song the game plays now (music_mirror.h, Now: nullptr none) and whether Windows' mixer
    // has the program muted (win_mixer.h), shown on the page too.
    bool SyncMusic(bool& normal, bool& off, int& volume, const char* song, bool paused, bool systemMute)
    {
        if (!on) return false;
        MpMusic ask;
        const bool asked = Link.PopMusic(ask);
        if (asked)
        {
            if (ask.normal >= 0) normal = ask.normal;
            if (ask.off >= 0) off = ask.off;
            if (ask.volume >= 0) volume = ask.volume;
        }
        const int session = Link.SessionCount();
        std::string name; // (the archive's symbols: anything else left out, so the line stays what the relay takes)
        for (const char* c = song ? song : ""; *c && name.size() < 48; c++)
            if (isalnum((unsigned char)*c) || *c == '_') name += *c;
        const std::string line = "{\"t\":\"music\",\"normal\":" + std::to_string(normal ? 1 : 0) + ",\"off\":" +
                                 std::to_string(off ? 1 : 0) + ",\"volume\":" + std::to_string(volume) + ",\"song\":\"" +
                                 name + "\",\"state\":\"" + (name.empty() ? "none" : paused ? "paused" : "playing") +
                                 "\",\"system_mute\":" + (systemMute ? "1" : "0") + "}\n";
        if (session && (session != MusicSession || line != MusicSaid))
        {
            Link.Send(line);
            MusicSession = session;
            MusicSaid = line;
        }
        return asked;
    }
    // How many times faster the game runs: the mutator's speed for everyone, the Turbo bonus on top.
    int SpeedFactor() { return on ? Fx.SpeedFactor() * RaceSpeed() : 1; }
    // The mutator's speed; a duellist's game at its own, as the Wi-Fi Club's link and its timeouts
    // go by the real clock (the race message's "duel" state with a duel named). The organiser's bug
    // pause (the same state, no duel) keeps the race's speed.
    // shortcut: a bug pause during a duel slows everyone told of the duel, upgrade if that matters.
    int RaceSpeed()
    {
        const MpRace r = Link.Race();
        return r.known && (r.state != "duel" || r.duel.empty()) ? r.speed : 1;
    }

    // Over the game's picture (the overlay canvas): the others on this map, the episode's time,
    // and the link's state for a few seconds when it changes. True if anything was drawn. `top`:
    // in the layouts other than the single-screen view, where the top screen is shown (its pixel
    // 0, 0 and its scale), for the others drawn on it; null when it is not shown. `depth`: the
    // world's depth under the canvas (the widescreen picture's, across all of it), to hide the
    // others behind the scenery; null: they are drawn over it. `screens`: in the other layouts, where
    // the two screens are shown together (what is under way goes around them).
    struct WorldDepth
    {
        const float* d = nullptr; // w x h, as GPU3D_Wide.h's FrontDepth
        int w = 0, h = 0;
        bool wMode = false;       // 1/W (W-buffering), else Z / 2^24
    };
    struct Area { int x, y, w, h; }; // (no member defaults: GCC refuses them in Draw's default argument)
    bool WantsDepth = false; // whether the last Draw had the others on the world (main.cpp then asks for its depth)
    bool Draw(Canvas& c, const MergedView& v, bool merged, bool paused, const MergedView* top = nullptr,
              const WorldDepth* depth = nullptr, const Area& screens = {0, 0, 0, 0})
    {
        WantsDepth = false;
        if (!on) return false;
        const std::map<int, MpPeer> peers = Link.Peers();
        // (After the copy: a time taken before it could be older than what the link stamps.)
        const uint32_t now = MpLink::NowMs();
        for (auto it = Shown.begin(); it != Shown.end();)
            it = peers.count(it->first) ? std::next(it) : Shown.erase(it);
        for (auto it = Trails.begin(); it != Trails.end();)
            it = peers.count(it->first) || it->first == OwnId ? std::next(it) : Trails.erase(it);
        const int ts = std::max(1, (int)std::lround(v.unit / 2.5f)); // text scale
        bool used = DrawStatus(c, peers, ts, now, paused);
        // The fog's middle: where the player stands on the picture (their body, from their position
        // and the camera), or the picture's middle when that is not known (a battle, a menu).
        float fogX = c.w / 2.0f, fogY = c.h / 2.0f;
        const MergedView* field = merged ? &v : top; // (where the overworld's picture is shown)
        {
            std::lock_guard<std::mutex> lock(Mutex);
            const int32_t body = (int32_t)std::min<int64_t>((int64_t)Self.fy + HeadHeight / 2, INT32_MAX);
            float px, py;
            if (field && HaveSelf && Cam.ok && Self.field && MpGame::Project(Cam, Self.fx, body, Self.fz, px, py))
            {
                fogX = field->originX + px * field->unit;
                fogY = field->originY + py * field->unit;
            }
        }
        // The Upside-down malus turns the game's picture round its middle, not this overlay (main.cpp):
        // what stands in the game is turned round here too.
        const bool flipped = Flipped();
        if (flipped) fogX = c.w - fogX, fogY = c.h - fogY;
        used |= DrawEffects(c, ts, now, (int)fogX, (int)fogY);
        used |= DrawRace(c, ts, now);
        used |= DrawWheel(c, ts, now);
        used |= DrawCompass(c, ts);
        used |= DrawNow(c, v, merged, screens, ts);
        used |= DrawPings(c, ts);
        MpCamera cam;
        MpState self;
        {
            std::lock_guard<std::mutex> lock(Mutex);
            if (!HaveSelf) return used;
            cam = Cam;
            self = Self;
        }
        if (!field || paused || !cam.ok || !self.field) return used;
        const Hider hide = MakeHider(c, field == &v ? depth : nullptr, *field, cam, self, flipped);
        const double clock = MpLink::ClockMs();
        for (const auto& it : peers)
        {
            const MpPeer& p = it.second;
            if (!p.hasState || !p.state.field || p.state.map != self.map || (int32_t)(now - p.heardMs) > (int32_t)StaleMs ||
                MpGame::Family(p.game) != Pair) // (the same pair of versions: the same maps)
            {
                Shown.erase(p.id);
                continue;
            }
            const Smooth at = Follow(p, clock);
            // (In 64 bits: a height near the top of the range, which the relay lets through,
            // would overflow.)
            const int32_t head = (int32_t)std::min<int64_t>((int64_t)at.fy + HeadHeight, INT32_MAX);
            const int32_t right = (int32_t)std::min<int64_t>((int64_t)at.fx + TileUnits, INT32_MAX);
            float footX, footY, headX, headY, rightX, rightY, feetDist;
            if (!MpGame::Project(cam, at.fx, at.fy, at.fz, footX, footY, &feetDist) ||
                !MpGame::Project(cam, at.fx, head, at.fz, headX, headY))
                continue;
            // (On a DS screen of its own, only who stands on it: beyond it is the other screen.)
            if (!merged && (footX < 0 || footX >= 256 || footY < 0 || footY >= 192)) continue;
            WantsDepth |= field == &v;
            const float x = field->originX + footX * field->unit, y = field->originY + footY * field->unit;
            // A texel of the sprites as large as the game draws them there: a tile is 16 of them.
            const float headScreenY = field->originY + headY * field->unit;
            // Their walking Pokemon (HeartGold, SoulSilver; on foot), behind them: drawn first when it
            // is further back, else after them.
            const bool follows = HaveFollowers && p.state.lead && p.state.mode == 0;
            const Smooth pet = follows ? Behind(p.id, at) : at;
            float petX = 0, petY = 0;
            const bool petShown = follows && MpGame::Project(cam, pet.fx, pet.fy, pet.fz, petX, petY) &&
                                  (merged || (petX >= 0 && petX < 256 && petY >= 0 && petY < 192));
            if (petShown && petY <= footY) used |= DrawFollower(c, cam, *field, p.state.lead, pet, hide, flipped);
            if (HaveSprites && MpGame::Project(cam, right, at.fy, at.fz, rightX, rightY))
                used |= DrawTrainer(c, p, at, x, y, std::fabs(rightX - footX) * field->unit / 16, ts, flipped, hide, feetDist);
            else if (flipped) // (its figure between the same two points turned round, the head below)
                used |= DrawPlayer(c, p, c.w - x, c.h - headScreenY, c.h - y, ts);
            else
                used |= DrawPlayer(c, p, x, y, headScreenY, ts);
            if (petShown && petY > footY) used |= DrawFollower(c, cam, *field, p.state.lead, pet, hide, flipped);
        }
        // The player's own walking Pokemon where the game has none (Black 2, White 2), as the others'
        // are drawn: a tile behind along their way, on foot only.
        if (OwnFollower && self.lead && self.mode == 0)
        {
            Smooth at { self.fx, self.fy, self.fz, self.dir };
            const bool moved = at.fx != Own.fx || at.fz != Own.fz;
            at.still = moved ? 0 : Own.still + 1;
            at.walked = Own.walked + (moved ? 1 : 0);
            Own = at;
            used |= DrawFollower(c, cam, *field, self.lead, Behind(OwnId, at), hide, flipped);
        }
        else
            Trails.erase(OwnId);
        return used;
    }

private:
    struct Config
    {
        std::string host, room, name, password;
        int port = 4747;
    };

    // Where a player is drawn: ShowLateMs after it was there, on a straight line between the
    // positions heard (15 a second, MpPeer::Where), so a walk goes on at its own pace however the
    // network spaces them.
    struct Smooth
    {
        int32_t fx = 0, fy = 0, fz = 0;
        int dir = 0;
        int still = 0;       // frames since it last moved
        uint32_t walked = 0; // frames it has moved, for the steps
    };

    static constexpr uint32_t StaleMs = 10000;             // a player not heard from is not drawn
    static constexpr uint32_t LostMs = 15000;              // a race not heard from holds the game
    static constexpr int SlowPingMs = 200;                 // a ping this long is shown in red (DrawPings)
    static constexpr uint32_t AutoSaveMs = 10000;          // the race's auto-save, every 10 s
    static constexpr int32_t HeadHeight = 24 * 4096;       // a trainer's height, a tile and a half
    static constexpr int32_t TileUnits = 16 * 4096;        // a tile, in the game's fixed point
    static constexpr int SpriteFeet = 28;                  // the sprites' texel row on the tile's middle
    static constexpr int StepFrames = 8;                   // frames a step is shown (two steps a tile)
    static constexpr double ShowLateMs = 150;              // the others are drawn this late: two positions and the network's jolts
    static constexpr float HideMargin = 4;                 // the world hides the others when nearer by this (a quarter of a tile)
    static constexpr float SelfSlack = 6;                  // how far the player's own sprite may be from where it is expected
    static constexpr int TrustFrames = 120;                // the world's depth used this long after the player's sprite was seen in it
    static constexpr uint32_t Colours[4] = { 0xE0E8590C, 0xE01971C2, 0xE02F9E44, 0xE0AE3EC9 }; // as on the race page

    Smooth Follow(const MpPeer& p, double clock)
    {
        Smooth at { p.state.fx, p.state.fy, p.state.fz, p.state.dir };
        p.Where(clock - ShowLateMs, at.fx, at.fy, at.fz, at.dir);
        auto found = Shown.find(p.id);
        if (found == Shown.end()) return Shown[p.id] = at;
        Smooth& s = found->second;
        const bool moved = at.fx != s.fx || at.fz != s.fz;
        at.still = moved ? 0 : s.still + 1;
        at.walked = s.walked + (moved ? 1 : 0);
        return s = at;
    }

    // Where a player's walking Pokemon is (HeartGold, SoulSilver): a tile behind them along the
    // way they came, as the games keep it, facing the way it goes (towards them when it stands).
    // A jump (a door, another map) starts the way again: it is then behind them, the way they face.
    Smooth Behind(int id, const Smooth& at)
    {
        std::deque<Smooth>& way = Trails[id];
        if (!way.empty() && (std::abs((double)way.front().fx - at.fx) > 2.0 * TileUnits ||
                             std::abs((double)way.front().fz - at.fz) > 2.0 * TileUnits))
            way.clear();
        if (way.empty() || way.front().fx != at.fx || way.front().fz != at.fz) way.push_front(at);
        Smooth f = at;
        double left = TileUnits;
        for (size_t i = 1; i < way.size(); i++)
        {
            const Smooth &a = way[i - 1], &b = way[i];
            const double dx = (double)b.fx - a.fx, dz = (double)b.fz - a.fz, d = std::hypot(dx, dz);
            if (d < left)
            {
                left -= d;
                continue;
            }
            f.fx = (int32_t)std::lround(a.fx + dx * left / d);
            f.fz = (int32_t)std::lround(a.fz + dz * left / d);
            f.fy = b.fy;
            f.dir = std::fabs(dx) > std::fabs(dz) ? (dx > 0 ? 2 : 3) : (dz > 0 ? 0 : 1); // (towards a: against b)
            way.resize(i + 1);
            return f;
        }
        static const int back[4][2] = { { 0, 1 }, { 0, -1 }, { 1, 0 }, { -1, 0 } }; // (up, down, left, right)
        f.fx = (int32_t)std::clamp((double)at.fx + back[at.dir & 3][0] * (double)TileUnits, (double)INT32_MIN, (double)INT32_MAX);
        f.fz = (int32_t)std::clamp((double)at.fz + back[at.dir & 3][1] * (double)TileUnits, (double)INT32_MIN, (double)INT32_MAX);
        return f;
    }

    // What the world shows in front of the others: its depth (WorldDepth) turned back into how far
    // from the camera it is, along its view in the world's units. Z-buffering's Z / 2^24 is
    // f / (f - n) * (1 - n / distance) with the camera's near and far planes; W-buffering's 1/W,
    // W the distance in the fixed point.
    struct Hider
    {
        const WorldDepth* depth = nullptr; // none: nothing hidden
        int cw = 0, ch = 0;
        bool flipped = false;
        float n = 0, f = 0;
        float nearer = 0; // how much nearer than their feet the game draws its sprites (MakeHider)
        // At the canvas' pixel (x, y) as the game's picture has it (not turned round).
        float At(int x, int y) const
        {
            const int wx = (int)((x + 0.5f) * depth->w / cw), wy = (int)((y + 0.5f) * depth->h / ch);
            if (wx < 0 || wy < 0 || wx >= depth->w || wy >= depth->h) return INFINITY;
            const float d = depth->d[(size_t)wy * depth->w + wx];
            if (depth->wMode) return d > 0 ? 1 / (d * 4096) : INFINITY;
            const float den = f - d * (f - n);
            return den > 0 ? n * f / den : INFINITY;
        }
    };
    // Whether the world is in front of a sprite `dist` away at the canvas' pixel (x, y) as drawn
    // (turned round with the Upside-down malus); by more than a quarter of a tile, so that what
    // stands beside it does not hide it.
    static bool Hidden(const Hider& h, float dist, int x, int y)
    {
        if (!h.depth) return false;
        if (h.flipped) x = h.cw - 1 - x, y = h.ch - 1 - y;
        return h.At(x, y) < dist - HideMargin;
    }
    // The world's depth, used once the player's own sprite is seen in it. The games draw their
    // sprites facing the camera, all of a sprite as far, nearer than their feet by the same few
    // units (17 on SoulSilver's Route 29, its follower too; 15 on White's Route 1, 9 in Black 2's
    // bedroom): measured here on the player's own
    // (DepthNearer), and the others drawn as far. Trusted for TrustFrames after the player's sprite
    // was last where it can be (behind a tree, it is not), so that a moment behind one changes
    // nothing; never when the camera's planes are read wrong, or its W is scaled.
    Hider MakeHider(const Canvas& c, const WorldDepth* depth, const MergedView& v, const MpCamera& cam, const MpState& self, bool flipped)
    {
        Hider h;
        if (!depth || !depth->d || depth->w <= 0 || depth->h <= 0 || (!depth->wMode && cam.nearZ <= 0))
        {
            DepthTrust = 0;
            return h;
        }
        h = Hider { depth, c.w, c.h, flipped, cam.nearZ, cam.farZ };
        const int32_t chest = (int32_t)std::min<int64_t>((int64_t)self.fy + HeadHeight / 2, INT32_MAX);
        float sx, sy, fx, fy, feetDist = 0, nearer = -1;
        if (MpGame::Project(cam, self.fx, chest, self.fz, sx, sy) && MpGame::Project(cam, self.fx, self.fy, self.fz, fx, fy, &feetDist))
            nearer = feetDist - h.At((int)(v.originX + sx * v.unit), (int)(v.originY + sy * v.unit));
        const bool ok = nearer > -SelfSlack && nearer < 2 * TileUnits / 4096.0f;
        if (ok) DepthNearer = DepthTrust > 0 ? DepthNearer + (nearer - DepthNearer) / 8 : nearer;
        DepthTrust = ok ? TrustFrames : std::max(0, DepthTrust - 1);
        if ((DepthTrust > 0) != DepthTrusted && DepthLogs < 20)
        {
            DepthLogs++;
            fprintf(stderr, "[pokerace] the others hidden behind the scenery: %s (%s, near %.1f far %.1f; the player's sprite %.1f nearer than their feet, %.1f away)\n",
                    DepthTrust > 0 ? "on" : "off", depth->wMode ? "1/W" : "Z", cam.nearZ, cam.farZ, nearer, feetDist);
        }
        DepthTrusted = DepthTrust > 0;
        if (!DepthTrusted) h.depth = nullptr;
        h.nearer = DepthNearer;
        return h;
    }

    // A player's walking Pokemon (MpState::lead) standing at `at`, stepping with them, as large as the
    // game draws them there; hidden behind the world as they are.
    bool DrawFollower(Canvas& c, const MpCamera& cam, const MergedView& field, int lead, const Smooth& at, const Hider& hide, bool flipped)
    {
        int size = 0;
        const int step = at.still < StepFrames / 2 ? (int)(at.walked / StepFrames % 2) : 0;
        const uint32_t* frame = Sprites.Follower(lead, (at.dir & 3) * 2 + step, size);
        if (!frame) return false;
        // (Its feet on the tile's middle a few texels above its bottom, like the trainers'.)
        const int feet = size - 4;
        const int32_t right = (int32_t)std::min<int64_t>((int64_t)at.fx + TileUnits, INT32_MAX);
        float fx, fy, rx, ry, feetDist;
        if (!MpGame::Project(cam, at.fx, at.fy, at.fz, fx, fy, &feetDist) || !MpGame::Project(cam, right, at.fy, at.fz, rx, ry))
            return false;
        const float texel = std::fabs(rx - fx) * field.unit / 16, x = field.originX + fx * field.unit, y = field.originY + fy * field.unit;
        if (texel < 0.25f || texel > c.h / 32.0f) return false;
        const float extent = size * texel, left = x - extent / 2, top = y - feet * texel;
        if (left + extent < 0 || left > c.w || top > c.h || top + extent < 0) return false;
        const float dist = feetDist - hide.nearer;
        c.ImageIf(flipped ? c.w - left - extent : left, flipped ? c.h - top - extent : top, texel, frame, size, size, 0, flipped, flipped,
                  [&](int px, int py) { return Hidden(hide, dist, px, py); });
        return true;
    }

    // A trainer's own sprite on their tile, facing their way, stepping while they move, with what
    // tells them from the player's own: a shadow and an outline in their colour, and their name
    // above them on that colour.
    // What the world hides of them (`hide`; their feet `feetDist` away) is left out, their name
    // kept above it all.
    bool DrawTrainer(Canvas& c, const MpPeer& p, const Smooth& at, float footX, float footY, float texel, int ts, bool flipped,
                     const Hider& hide, float feetDist)
    {
        if (texel < 0.25f || texel > c.h / 32.0f) return false;
        const int size = MpSprites::Size;
        const float left = footX - size / 2 * texel, top = footY - SpriteFeet * texel;
        if (left + size * texel < 0 || left > c.w || top > c.h || top + size * texel < 0) return false;
        const int step = at.still < StepFrames / 2 ? (int)(at.walked / StepFrames % 4) : 0;
        // On a bike or surfing (the player state, 1 and 2 in all four games), as their game draws them.
        const int ride = p.state.mode == 1 || p.state.mode == 2 ? p.state.mode : 0;
        const uint32_t* frame = Sprites.Frame(p.state.gender, (at.dir & 3) * 4 + step, ride);
        if (!frame) return false;
        const uint32_t colour = Colours[p.colour & 3] | 0xFF000000;
        // `flipped`: the Upside-down malus turns the game's picture round, not this one (main.cpp),
        // so all of it is turned round the picture's middle here, the name kept the right way up.
        const auto X = [&](float x, float w) { return flipped ? c.w - x - w : x; };
        const auto Y = [&](float y, float h) { return flipped ? c.h - y - h : y; };
        const auto Ellipse = [&](float cy, float rx, float ry, uint32_t argb) { // (row by row)
            for (int dy = (int)-ry; dy <= (int)ry; dy++)
            {
                const float half = rx * std::sqrt(std::max(0.0f, 1 - (dy / ry) * (dy / ry)));
                c.Fill((int)X(footX - half, 2 * half), (int)Y(cy + dy, 1), (int)(2 * half), 1, argb);
            }
        };
        const float o = std::max(2.0f, texel), extent = size * texel;
        const float dist = feetDist - hide.nearer;
        const auto hidden = [&](int x, int y) { return Hidden(hide, dist, x, y); };
        // (The shadow, or the Pokemon surfed on, as a whole: left out with the feet.)
        const bool feetHidden = hidden((int)X(footX, 0), (int)Y(footY - 2 * texel, 0));
        if (!feetHidden && ride == 2)
        {
            // The Pokemon they surf on: the games draw it as a model of its own, so its back in the
            // water here, longer the way they go, ringed in their colour where the shadow would be.
            const bool side = (at.dir & 3) >= 2;
            const float rx = (side ? 14 : 10) * texel, ry = (side ? 6 : 8) * texel, cy = footY - 2 * texel;
            Ellipse(cy, rx + o, ry + o, colour);
            Ellipse(cy, rx, ry, 0xFF5070A0);
        }
        else if (!feetHidden) // the shadow under the feet
            Ellipse(footY, 9 * texel, 3.5f * texel, (colour & 0x00FFFFFF) | 0xA0000000);
        // The outline: the sprite in their colour, a little to each side, under the sprite itself.
        const float sides[4][2] = { { -o, 0 }, { o, 0 }, { 0, -o }, { 0, o } };
        for (const auto& d : sides)
            c.ImageIf(X(left + d[0], extent), Y(top + d[1], extent), texel, frame, size, size, colour, flipped, flipped, hidden);
        c.ImageIf(X(left, extent), Y(top, extent), texel, frame, size, size, 0, flipped, flipped, hidden);
        const int tw = Canvas::TextWidth(p.name, ts);
        const int bx = (int)X(footX - tw / 2.0f - 2 * ts, tw + 3 * ts), by = (int)Y(top - 10 * ts, 11 * ts);
        c.Fill(bx, by, tw + 3 * ts, 11 * ts, colour);
        c.Text(bx + 2 * ts, by + 2 * ts, p.name, ts, 0xFFFFFFFF);
        return true;
    }

    // A figure in the player's colour standing on their tile (a dark outline, a white band on
    // the side they face), their name above it.
    bool DrawPlayer(Canvas& c, const MpPeer& p, float footX, float footY, float headY, int ts)
    {
        const float h = footY - headY;
        if (h < 4 || h > c.h) return false;
        const int w = std::max(3, (int)(h * 0.5f)), x = (int)(footX - w / 2.0f), y = (int)headY, hh = (int)h;
        if (x + w < 0 || x > c.w || y > c.h || y + hh < 0) return false;
        const uint32_t colour = Colours[p.colour & 3];
        const int o = std::max(1, ts / 2);
        c.Fill(x - o, y - o, w + 2 * o, hh + 2 * o, 0xC0101010);
        c.Fill(x, y, w, hh, colour);
        const int band = std::max(1, w / 4);
        switch (p.state.dir)
        {
        case 0: c.Fill(x, y, w, band, 0xE0FFFFFF); break;              // up: away from the camera
        case 1: c.Fill(x, y + hh / 3, w, band, 0xE0FFFFFF); break;     // down: towards it, a face
        case 2: c.Fill(x, y, band, hh, 0xE0FFFFFF); break;             // left
        default: c.Fill(x + w - band, y, band, hh, 0xE0FFFFFF); break; // right
        }
        const int tw = Canvas::TextWidth(p.name, ts);
        const int tx = (int)(footX - tw / 2.0f), ty = y - 10 * ts;
        c.Fill(tx - ts, ty - ts, tw + ts, 9 * ts, 0xB0000000);
        c.Text(tx, ty, p.name, ts, 0xFFFFFFFF);
        return true;
    }

    bool RaceHolds()
    {
        const MpRace r = Link.Race();
        return r.gameOver || (r.known && (r.state == "paused" || r.state == "over" || LinkLost(r)));
    }

    // A race with the mutator's locks on and nothing from the relay for a while (it says the race
    // every 5 s): the game waits for it, so time played offline is never the race's. (A game that
    // never reached the relay is not held: the relay sees its play time when it does.)
    static bool LinkLost(const MpRace& r)
    {
        return r.locked && r.state != "idle" && MpLink::NowMs() - r.heardMs > LostMs;
    }

    static std::string Clock(int64_t ms)
    {
        const int64_t s = (ms + 999) / 1000;
        char text[16];
        snprintf(text, sizeof text, "%d:%02d", (int)(s / 60), (int)(s % 60));
        return text;
    }

    // A blackout's black screen, a freeze's banner, the time the timed effects have left (top
    // left, green for a bonus, red for a malus), and for a few seconds what an effect just did.
    bool DrawEffects(Canvas& c, int ts, uint32_t now, int cx, int cy)
    {
        bool used = false;
        auto banner = [&](const std::string& text, uint32_t argb) {
            const int bs = ts * 3, bw = Canvas::TextWidth(text, bs);
            c.Text((c.w - bw) / 2, c.h / 2 - 4 * bs, text, bs, argb);
        };
        if (Fx.Parading()) used |= Parade.Draw(c); // (under the fog and the black screen, as the game is)
        if (Fx.Foggy() && !Fx.Blackout())
        {
            // Dark all round but a circle round the player (cx, cy), its edge a band of thinner fog
            // (row by row, two pixels at a time).
            const int clear = c.h / 5, edge = c.h / 4, step = 2;
            auto half = [&](int r, int dy) { return dy * dy < r * r ? (int)std::sqrt((double)(r * r - dy * dy)) : 0; };
            for (int y = 0; y < c.h; y += step)
            {
                const int outer = half(edge, y - cy), inner = half(clear, y - cy);
                c.Fill(0, y, cx - outer, step, 0xF2000000);
                c.Fill(cx + outer, y, c.w - cx - outer, step, 0xF2000000);
                if (outer > inner)
                {
                    c.Fill(cx - outer, y, outer - inner, step, 0xA0000000);
                    c.Fill(cx + inner, y, outer - inner, step, 0xA0000000);
                }
            }
            used = true;
        }
        if (Fx.Blackout())
        {
            c.Fill(0, 0, c.w, c.h, 0xFF000000);
            banner("ECRAN NOIR", 0xFF404040);
            used = true;
        }
        else if (Fx.Frozen())
        {
            c.Fill(0, c.h / 2 - 7 * ts * 3, c.w, 10 * ts * 3, 0xB0000000);
            banner("GELE", 0xFF8FD3FF);
            used = true;
        }
        // The timed effects, then what the effects just did, in one small column at the left, below
        // the episode's clock (and a duel's line under it: DrawRace), so that none covers another
        // nor much of the game.
        const int s = ts, x = 4 * s, big = ts + 1;
        int y = 3 * ts + (Link.Race().state == "duel" ? 24 : 13) * big;
        const auto running = Fx.Running();
        for (const MpEffects::Timed& t : running)
        {
            if (t.ms <= 0) continue;
            const std::string line = std::string(t.name) + "  " + Clock(t.ms);
            c.Fill(x - 2 * s, y - 2 * s, Canvas::TextWidth(line, s) + 4 * s, 11 * s, t.bonus ? 0xD02F9E44 : 0xD0C92A2A);
            c.Text(x, y, line, s, 0xFFFFFFFF);
            y += 12 * s;
            used = true;
        }
        for (const Note& n : Toasts)
        {
            if ((int32_t)(n.until - now) <= 0) continue;
            // (A random event's announcement, "EVENEMENT : X", goes once its countdown "X  29:56" is
            // on: the same words twice. It comes first, as a note of its own: pokerace/episodes.py.)
            if (n.relay && std::any_of(running.begin(), running.end(), [&](const MpEffects::Timed& t)
                                       { return t.ms > 0 && n.text == std::string("EVENEMENT : ") + t.name; }))
                continue;
            // (What it does in a line below, and who or what sent it under that, when the relay says.)
            const int tw = Canvas::TextWidth(n.text, s), hw = n.hint.empty() ? 0 : Canvas::TextWidth(n.hint, s),
                      sw = n.src.empty() ? 0 : Canvas::TextWidth(n.src, s), lines = 1 + (hw > 0) + (sw > 0);
            c.Fill(x - 2 * s, y - 2 * s, std::max({tw, hw, sw}) + 4 * s, (9 * lines + 2) * s, n.text.rfind("BONUS", 0) == 0 ? 0xD02F9E44 : 0xD0C92A2A);
            c.Text(x, y, n.text, s, 0xFFFFFFFF);
            if (hw) c.Text(x, y + 9 * s, n.hint, s, 0xFFF0F0F0);
            if (sw) c.Text(x, y + 9 * (lines - 1) * s, n.src, s, 0xFFFFD43B);
            y += (9 * lines + 3) * s;
            used = true;
        }
        return used;
    }

    // What is under way for this player, as the relay lists it (pokerace/underway.py), all the time:
    // at the bottom of the left margin beside the DS picture, above the link's status line, its words
    // wrapped to the margin's width. With hardly any margin: in the other layouts under the screens
    // when it fits there (two screens side by side fill the width, and it hid the battle's words),
    // else a narrow column at the picture's edge. Green a bonus, red a malus, blue to know, lighter
    // than the effects' column: it stays.
    bool DrawNow(Canvas& c, const MergedView& v, bool merged, const Area& screens, int ts)
    {
        const std::vector<MpNowRow> rows = Link.Now();
        if (rows.empty()) return false;
        const int s = ts, x = 4 * s, status = 12 * s, narrow = 12; // (status: the link's line under it)
        const int beside = ((merged ? (int)v.originX : screens.x) - 6 * s) / (6 * s);
        const int below = !merged && screens.w ? c.h - (screens.y + screens.h) : 0;
        std::vector<std::vector<std::string>> lines;
        int height = 0;
        auto wrap = [&](int chars) {
            lines.clear();
            height = 0;
            for (const MpNowRow& r : rows)
            {
                lines.push_back(Launcher::Wrap(r.text, chars));
                height += ((int)lines.back().size() * 9 + 3) * s;
            }
        };
        wrap(std::max(narrow, beside));
        if (beside < narrow && below > 0)
        {
            wrap(std::max(narrow, (c.w - 2 * x) / (6 * s)));
            if (height + status > below) wrap(narrow);
        }
        int y = c.h - status - height;
        for (size_t i = 0; i < rows.size(); i++)
        {
            int w = 0;
            for (const std::string& l : lines[i]) w = std::max(w, Canvas::TextWidth(l, s));
            const char k = rows[i].kind;
            c.Fill(x - 2 * s, y - 2 * s, w + 4 * s, ((int)lines[i].size() * 9 + 2) * s, k == 'b' ? 0xA02F9E44 : k == 'm' ? 0xA0C92A2A : 0xA02470A8);
            for (const std::string& l : lines[i])
            {
                c.Text(x, y, l, s, 0xFFFFFFFF);
                y += 9 * s;
            }
            y += 3 * s;
        }
        return true;
    }

    static float Mod(float a, float n) { return a - n * std::floor(a / n); }

    // The wheel turning for this player (pokerace/server.py, Hub.wheel), as the race pages draw it:
    // slices as wide as their chances, the bonuses green and the maluses red, slowing down onto its
    // result for as long as the relay says, in blocks as large as the font's pixels. Under it the
    // prize at the pointer, then the one it gave, for WheelShowMs (its effect's own message comes
    // then too). Over the race's banner: the band behind it takes its place.
    bool DrawWheel(Canvas& c, int ts, uint32_t now)
    {
        const MpWheel w = Link.Wheel();
        const int32_t age = std::max<int32_t>(0, (int32_t)(now - w.heardMs)); // (it may come after `now`)
        if (w.slots.empty() || age > w.secs * 1000 + WheelShowMs) return false;
        const float tau = 6.2831853f, pointer = -tau / 4; // (the pointer at the top)
        std::vector<float> starts(1, 0.0f); // each slice's start, then the end, in turns from angle 0
        int total = 0;
        for (const MpWheel::Slot& s : w.slots) total += s.share;
        for (const MpWheel::Slot& s : w.slots) starts.push_back(starts.back() + (float)s.share / total);
        if (w.serial != WheelSerial)
        {
            // A new wheel (or this one stopped at once): from where it is, several turns and onto
            // its result, a little off its middle as on the pages.
            WheelSerial = w.serial;
            WheelFrom = Mod(WheelAngle, tau);
            const float stop = (starts[w.result] * 0.6f + starts[w.result + 1] * 0.4f) * tau;
            WheelTo = WheelFrom + WheelTurns * tau + Mod(pointer - stop - WheelFrom, tau);
        }
        const float k = w.secs ? std::min(1.0f, age / (w.secs * 1000.0f)) : 1.0f;
        const bool landed = k >= 1;
        WheelAngle = WheelFrom + (WheelTo - WheelFrom) * (1 - std::pow(1 - k, 4.0f));
        auto slotAt = [&](float angle) {
            const float turn = Mod(angle - WheelAngle, tau) / tau;
            size_t i = 0;
            while (i + 2 < starts.size() && turn >= starts[i + 1]) i++;
            return i;
        };
        // The slices' colours (web/wheel.js's), the others dimmed once it has stopped.
        static const uint32_t bonusColours[] = { 0xFF2B8A3E, 0xFF1971C2, 0xFF0B7285, 0xFF5C940D, 0xFF3B5BDB, 0xFF087F5B, 0xFF1864AB, 0xFF66A80F };
        static const uint32_t malusColours[] = { 0xFFC92A2A, 0xFFD9480F, 0xFFA61E4D, 0xFFE67700, 0xFF862E9C, 0xFFE03131, 0xFFC2255C, 0xFFF08C00, 0xFF5F3DC4 };
        std::vector<uint32_t> colours;
        int bonuses = 0, maluses = 0;
        for (size_t i = 0; i < w.slots.size(); i++)
        {
            const uint32_t col = w.slots[i].bonus ? bonusColours[bonuses++ % 8] : malusColours[maluses++ % 9];
            colours.push_back(landed && (int)i != w.result ? 0xFF000000 | ((col >> 1) & 0x7F7F7F) : col);
        }
        const int b = ts, r = std::max(20, c.h / 5 / b), s = ts + 1; // a block, the radius in blocks, the text's scale
        const int cx = c.w / 2, cy = c.h / 2 - 4 * s, top = cy - r * b - 14 * s;
        const bool joker = w.joker && !landed; // (the player's Joker may still turn it again: a line under it)
        c.Fill(0, top, c.w, 2 * r * b + (joker ? 50 : 38) * s, 0xB0000000);
        const std::string title = !landed ? "LA ROUE TOURNE" : w.slots[w.result].bonus ? "BONUS !" : "MALUS !";
        c.Text((c.w - Canvas::TextWidth(title, s)) / 2, top + 3 * s, title, s,
               !landed ? 0xFFFFFFFF : w.slots[w.result].bonus ? 0xFF69DB7C : 0xFFFF8787);
        for (int y = -r; y <= r; y++)
            for (int x = -r; x <= r; x++)
            {
                const int d2 = x * x + y * y;
                if (d2 > r * r) continue;
                uint32_t col = 0xFFFFFFFF; // (the rim, the middle, and a line between two slices)
                if (d2 < (r - 1) * (r - 1) && d2 > r * r / 49)
                {
                    const float angle = std::atan2((float)y, (float)x);
                    const size_t i = slotAt(angle);
                    const float turn = Mod(angle - WheelAngle, tau) / tau;
                    const float edge = std::min(turn - starts[i], starts[i + 1] - turn) * tau * std::sqrt((float)d2);
                    if (w.slots.size() == 1 || edge >= 0.6f) col = colours[i];
                }
                c.Fill(cx + x * b, cy + y * b, b, b, col);
            }
        // The pointer, over the rim at the top: yellow with a dark edge.
        const int ph = 8 * b, pw = 5 * b, py = cy - r * b - 3 * b;
        for (int edge = 1; edge >= 0; edge--) // (the dark edge first, all of it, then the yellow over it)
            for (int i = 0; i <= ph; i++)
            {
                const int half = pw * (ph - i) / ph + edge * b;
                c.Fill(cx - half, py + i - edge * b, 2 * half + 1, 1, edge ? 0xFF1D1D1F : 0xFFFFD43B);
            }
        // The prize at the pointer: in a frame once it is the one given.
        const MpWheel::Slot& at = w.slots[landed ? w.result : slotAt(pointer)];
        const int ls = Canvas::TextWidth(at.label, s) + 8 * s <= c.w ? s : ts, lw = Canvas::TextWidth(at.label, ls);
        const int ly = cy + (r + 5) * b + 4 * s;
        if (landed) c.Fill((c.w - lw) / 2 - 4 * ls, ly - 3 * ls, lw + 8 * ls, 13 * ls, 0xFFFFD43B);
        c.Fill((c.w - lw) / 2 - 3 * ls, ly - 2 * ls, lw + 6 * ls, 11 * ls, at.bonus ? 0xFF2F9E44 : 0xFFC92A2A);
        c.Text((c.w - lw) / 2, ly, at.label, ls, 0xFFFFFFFF);
        if (joker)
        {
            // (The Joker is played from the player page, pokerace/web/player.html: the game cannot.)
            static const std::string hint = "JOKER : JOUE-LE SUR TA PAGE JOUEUR";
            const int hs = Canvas::TextWidth(hint, s) + 8 * s <= c.w ? s : ts;
            c.Text((c.w - Canvas::TextWidth(hint, hs)) / 2, ly + 13 * s, hint, hs, 0xFFFFD43B);
        }
        return true;
    }

    // The episode's time, top centre (red in its last minute), and while the race holds the game
    // a banner across the picture. (The overlay's font has no accents or apostrophes.)
    bool DrawRace(Canvas& c, int ts, uint32_t now)
    {
        const MpRace r = Link.Race();
        if (r.gameOver)
        {
            // The camp's Pokemon all dead (pokerace/camps.py): the game held under this till the
            // player starts again on another ROM, or the organiser lifts it.
            Banner(c, ts, "GAME OVER", "VEUILLEZ CHANGER DE ROM ET RECOMMENCER", 0xD08B1A1A);
            return true;
        }
        if (!r.known || r.state == "idle") return false;
        int left = r.leftMs;
        if (r.state == "running") left = std::max(0, left - (int)(now - r.heardMs));
        const int s = (left + 999) / 1000;
        char clock[32];
        snprintf(clock, sizeof clock, "EP %d  %02d:%02d", r.episode, s / 60, s % 60);
        const int big = ts + 1, tw = Canvas::TextWidth(clock, big), x = (c.w - tw) / 2, y = 3 * ts;
        c.Fill(x - 3 * big, y - 2 * big, tw + 5 * big, 11 * big, 0xC0000000);
        c.Text(x, y, clock, big, r.state != "running" ? 0xFFFFD75E : s <= 60 ? 0xFFFF6B6B : 0xFFFFFFFF);
        if (r.state == "duel")
        {
            // This player duels: their game runs, the others' wait, the clock stands still. With no
            // duel named it is the organiser's bug pause: every game runs, the clock still.
            const bool bug = r.duel.empty();
            const std::string line = bug ? "PAUSE : CHRONO ARRETE - JEU LIBRE" : "DUEL " + r.duel + " : CHRONO ARRETE";
            const int lw = Canvas::TextWidth(line, ts + 1);
            c.Fill((c.w - lw) / 2 - 3 * big, y + 11 * big, lw + 6 * big, 11 * big, bug ? 0xD02470A8 : 0xD0C92A2A);
            c.Text((c.w - lw) / 2, y + 13 * big, line, ts + 1, 0xFFFFFFFF);
        }
        const bool lost = LinkLost(r);
        if (r.state == "paused" || r.state == "over" || lost)
        {
            const bool duel = !r.duel.empty() && !lost;
            const std::string banner = lost ? "CONNEXION PERDUE" : duel ? "DUEL EN COURS" : r.state == "over" ? "EPISODE " + std::to_string(r.episode) + " TERMINE" : "PAUSE";
            const std::string sub = lost ? "RECONNEXION AU SERVEUR" : duel ? r.duel : "EN ATTENTE DE L ORGANISATEUR";
            if (r.state == "over" && !duel && !lost && !r.recap.empty())
                RecapBanner(c, ts, banner, sub, r.recap);
            else
                Banner(c, ts, banner, sub, 0xB0000000);
        }
        return true;
    }

    // An episode over, with the relay's recap of it (pokerace: Hub._recap_for): the banner higher up,
    // below the clock, and under it what mattered in the episode, each line wrapped by words to the
    // picture's width, as many as fit (the rest is in the player page's history). The bilans in yellow.
    static void RecapBanner(Canvas& c, int ts, const std::string& banner, const std::string& sub, const std::vector<std::string>& recap)
    {
        const int bs = ts * 2, pad = 4 * ts;
        const int ls = (c.w - 2 * pad) / (6 * (ts + 1)) >= 60 ? ts + 1 : ts; // (the larger letters when 60 fit a line)
        const size_t cols = (size_t)std::max(20, (c.w - 2 * pad) / (6 * ls));
        std::vector<std::pair<std::string, bool>> lines; // (a line, and whether it is a bilan's)
        for (const std::string& line : recap)
        {
            const bool bilan = line.rfind("BILAN", 0) == 0;
            std::string rest = "- " + line;
            while (rest.size() > cols)
            {
                size_t n = rest.rfind(' ', cols);
                if (n == std::string::npos || n < 4) n = cols;
                lines.push_back({rest.substr(0, n), bilan});
                rest = "  " + rest.substr(rest[n] == ' ' ? n + 1 : n);
            }
            lines.push_back({rest, bilan});
        }
        const int top = 3 * ts + 14 * (ts + 1); // (below the episode's clock)
        const int head = pad + 9 * bs + 11 * ls; // (the banner, the line under it, a gap)
        const int fit = std::max(0, (c.h - top - head - pad - 2 * ts) / (10 * ls));
        if ((int)lines.size() > fit) lines.resize(fit);
        c.Fill(0, top, c.w, head + (int)lines.size() * 10 * ls + pad, 0xC8000000);
        c.Text((c.w - Canvas::TextWidth(banner, bs)) / 2, top + pad, banner, bs, 0xFFFFFFFF);
        c.Text((c.w - Canvas::TextWidth(sub, ls)) / 2, top + pad + 9 * bs, sub, ls, 0xFFD0D0D0);
        int y = top + head;
        for (const auto& [line, bilan] : lines)
        {
            c.Text(pad, y, line, ls, bilan ? 0xFFFFD43B : 0xFFF0F0F0);
            y += 10 * ls;
        }
    }

    // A banner across the picture: large words, and a line under them (smaller if it is too wide).
    static void Banner(Canvas& c, int ts, const std::string& banner, const std::string& sub, uint32_t fill)
    {
        const int bs = ts * 3, bw = Canvas::TextWidth(banner, bs);
        const int ss = Canvas::TextWidth(sub, ts + 1) + 8 * ts <= c.w ? ts + 1 : ts, sw = Canvas::TextWidth(sub, ss);
        // (The band holds the small line too, the glyphs being 7 high; a little above the middle, as before.)
        const int by = c.h / 2 - (12 * bs + 7 * ss) / 2;
        c.Fill(0, by - 3 * bs, c.w, 14 * bs + 7 * ss, fill);
        c.Text((c.w - bw) / 2, by, banner, bs, 0xFFFFFFFF);
        c.Text((c.w - sw) / 2, by + 9 * bs, sub, ss, 0xFFD0D0D0);
    }

    // The link's line, bottom left: while it is not in a room, in the pause menu, and for a few
    // seconds after it changes (someone joining or leaving).
    // The compass (the Player page's, player.html; the relay's lines, Hub._compass): at the top right,
    // on the overworld, an arrow (north up: the game's z grows southwards) and how many tiles away
    // each player the game shows is, and the Soul-Link teammate with the leash's most, in red near it.
    bool DrawCompass(Canvas& c, int ts)
    {
        {
            std::lock_guard<std::mutex> lock(Mutex);
            if (!HaveSelf || !Self.field) return false;
        }
        const int s = ts + 1, box = 9 * s;
        int y = 3 * ts + 13 * s; // (below the episode's clock, as the timed effects on the left)
        const float turn = Flipped() ? -1.0f : 1.0f; // (the game's picture turned round: so are the ways to the others)
        bool used = false;
        for (const MpCompassRow& r : Link.Compass())
        {
            const int apart = std::max(std::abs(r.dx), std::abs(r.dz));
            const std::string line = r.name + "  " + std::to_string(apart) + (r.most ? "/" + std::to_string(r.most) : "");
            const int tw = Canvas::TextWidth(line, s), x = c.w - 4 * s - tw, ax = x - 3 * s - box;
            const bool stretched = r.most && apart * 5 > r.most * 4; // (past 80 % of the leash, as the page says)
            c.Fill(ax - 2 * s, y - 2 * s, box + tw + 7 * s, 11 * s, stretched ? 0xD0C92A2A : 0xC0000000);
            // The arrow: dots from the box's middle towards the player, the last one larger.
            const float cx = ax + box / 2.0f, cy = y + 3.5f * s, len = std::sqrt((float)r.dx * r.dx + (float)r.dz * r.dz);
            if (len < 0.5f) c.Fill((int)cx - s, (int)cy - s, 2 * s, 2 * s, 0xFFFFD75E);
            for (int k = -3; k <= 3 && len >= 0.5f; k++)
            {
                const int d = k == 3 ? 2 * s : s;
                c.Fill((int)std::lround(cx + turn * r.dx / len * k * 1.2f * s) - d / 2,
                       (int)std::lround(cy + turn * r.dz / len * k * 1.2f * s) - d / 2, d, d, 0xFFFFD75E);
            }
            c.Text(x, y, line, s, 0xFFFFFFFF);
            y += 13 * s;
            used = true;
        }
        return used;
    }

    // Each player's ping to the relay (pokerace/server.py, Hub._pings), small at the bottom right, in
    // the room's order: their name and the time there and back, this game's own in yellow, a slow one
    // (SlowPingMs) in red. On the overworld only: in a battle or a menu that corner is the touch
    // screen's buttons (it hid the battle's POKEMON).
    bool DrawPings(Canvas& c, int ts)
    {
        {
            std::lock_guard<std::mutex> lock(Mutex);
            if (!HaveSelf || !Self.field) return false;
        }
        const std::vector<MpPingRow> rows = Link.Pings();
        if (rows.empty()) return false;
        std::vector<std::string> lines;
        int w = 0;
        for (const MpPingRow& r : rows)
        {
            lines.push_back(r.name + " " + std::to_string(r.ms) + " MS");
            w = std::max(w, Canvas::TextWidth(lines.back(), ts));
        }
        const int x = c.w - 4 * ts - w;
        int y = c.h - 3 * ts - (int)rows.size() * 9 * ts;
        c.Fill(x - 2 * ts, y - 2 * ts, w + 4 * ts, (int)rows.size() * 9 * ts + 2 * ts, 0xA0000000);
        for (size_t i = 0; i < rows.size(); i++, y += 9 * ts)
        {
            const int tx = c.w - 4 * ts - Canvas::TextWidth(lines[i], ts); // (right-aligned)
            c.Text(tx, y, lines[i], ts, rows[i].ms >= SlowPingMs ? 0xFFFF6B6B : rows[i].id == Link.MyId() ? 0xFFFFD75E : 0xFFFFFFFF);
        }
        return true;
    }

    bool DrawStatus(Canvas& c, const std::map<int, MpPeer>& peers, int ts, uint32_t now, bool paused)
    {
        std::string line = Link.Status();
        if (Link.MyId()) line += "  " + std::to_string(peers.size() + 1) + (peers.empty() ? " PLAYER" : " PLAYERS");
        if (line != LastStatus)
        {
            LastStatus = line;
            StatusSince = now;
        }
        if (line.empty() || (Link.MyId() && !paused && now - StatusSince > 5000)) return false;
        const int tw = Canvas::TextWidth(line, ts), x = 4 * ts, y = c.h - 12 * ts;
        c.Fill(x - 2 * ts, y - 2 * ts, tw + 3 * ts, 11 * ts, 0xC0000000);
        c.Text(x, y, line, ts, Link.MyId() ? 0xFFFFFFFF : 0xFFFFD75E);
        return true;
    }

    static std::string Trim(const std::string& s)
    {
        size_t a = 0, b = s.size();
        while (a < b && isspace((unsigned char)s[a])) a++;
        while (b > a && isspace((unsigned char)s[b - 1])) b--;
        return s.substr(a, b - a);
    }

    // A name as the relay wants it (A-Z, 0-9, space, - and _, up to 12): accented letters without
    // their accents (UTF-8, as Notepad saves), anything else left out. A friend's "Théo" used to
    // turn PokéRace off with only a line in game.log.
    static std::string PlainName(const std::string& s)
    {
        // U+00C0 to U+00FF (C3 80 to C3 BF in UTF-8); '?': no letter for it.
        static const char latin[] = "AAAAAAACEEEEIIIIDNOOOOO?OUUUUY?SAAAAAAACEEEEIIIIDNOOOOO?OUUUUY?Y";
        std::string out;
        for (size_t i = 0; i < s.size(); i++)
        {
            const unsigned char ch = (unsigned char)s[i];
            if (ch == 0xC3 && i + 1 < s.size() && ((unsigned char)s[i + 1] & 0xC0) == 0x80)
            {
                const char plain = latin[(unsigned char)s[++i] & 0x3F];
                if (plain != '?') out += plain;
            }
            else if (ch < 0x80 && (isalnum(ch) || ch == ' ' || ch == '-' || ch == '_'))
                out += (char)toupper(ch);
        }
        return Trim(Trim(out).substr(0, 12));
    }

    // pokerace.cfg, then the environment; false (and nothing said) when there is no server, and
    // false with a line in game.log when something in it cannot be used.
    static bool LoadConfig(const std::string& path, Config& c)
    {
        std::string server;
        std::ifstream f(path);
        std::string line;
        while (std::getline(f, line))
        {
            line = Trim(line);
            const size_t eq = line.find('=');
            if (line.empty() || line[0] == '#' || eq == std::string::npos) continue;
            const std::string k = Trim(line.substr(0, eq)), val = Trim(line.substr(eq + 1));
            if (k == "server") server = val;
            else if (k == "room") c.room = val;
            else if (k == "name") c.name = val;
            else if (k == "password") c.password = val;
        }
        if (const char* e = getenv("SSR_MP_SERVER")) server = e;
        if (const char* e = getenv("SSR_MP_ROOM")) c.room = e;
        if (const char* e = getenv("SSR_MP_NAME")) c.name = e;
        if (const char* e = getenv("SSR_MP_PASSWORD")) c.password = e;
        if (server.empty()) return false;
        const size_t colon = server.rfind(':');
        c.host = colon == std::string::npos ? server : server.substr(0, colon);
        if (colon != std::string::npos) c.port = atoi(server.c_str() + colon + 1);
        // (The relay's own rules, so that a mistake shows here rather than as its refusal.)
        auto upper = [](std::string s) {
            for (char& ch : s) ch = (char)toupper((unsigned char)ch);
            return s;
        };
        c.room = upper(c.room);
        c.name = PlainName(c.name);
        const bool roomOk = c.room.size() >= 3 && c.room.size() <= 12 &&
                            std::all_of(c.room.begin(), c.room.end(), [](char ch) { return isalnum((unsigned char)ch); });
        const bool nameOk = !c.name.empty() && c.name.size() <= 12 && std::all_of(c.name.begin(), c.name.end(), [](char ch) {
            return isalnum((unsigned char)ch) || ch == ' ' || ch == '-' || ch == '_';
        });
        if (c.host.empty() || c.port <= 0 || c.port > 65535 || !roomOk || !nameOk)
        {
            fprintf(stderr, "[pokerace] %s: needs server=host:port, room= (3 to 12 letters or digits) and name= (up to 12)\n",
                path.c_str());
            return false;
        }
        if (c.password.size() > 64)
        {
            fprintf(stderr, "[pokerace] %s: password= is longer than 64 characters\n", path.c_str());
            return false;
        }
        return true;
    }

    MpGame Game;
    MpRules Rules; // the random events that change the game's rules
    MpGive Give;   // the streak's legend, given to the party
    MpPalPad PalPad; // Black 2 and White 2's friend codes
    MpLink Link;
    MpEffects Fx;
    MpSprites Sprites;             // the trainers' sprites, read from the ROM
    bool HaveSprites = false;
    MpParade Parade;               // the Pokemon invasion's, read from the ROM
    bool HaveParade = false;
    const char* ParadeArchive = nullptr; // (its archive in the ROM, and whether the fifth generation's)
    bool ParadeGen5 = false;
    std::string RomPath;
    std::vector<MpEffect> Waiting; // (main thread) data effects waiting for the overworld
    // What the effects just did, oldest first, each shown until its `until`: several at once, as a
    // bipolar episode's announcement and its four events come together (pokerace/episodes.py).
    struct Note
    {
        std::string text;
        std::string hint;          // what that does, in a line below (may be empty)
        uint32_t until = 0;
        bool relay = false;        // its words the relay's (an announcement), not the game's own refusal
        std::string src;           // who or what sent it, in a third line (may be empty)
    };
    static constexpr size_t MaxToasts = 5;
    std::vector<Note> Toasts;
    int64_t LastTickMs = 0;        // Tick's last turn
    bool AutoChecked = false;      // the auto-save looked for, once a race was heard of
    bool AutoDirty = false;        // an effect since the last auto-save
    uint32_t AutoSavedMs = 0;      // MpLink::NowMs() of the last one
    int MatrixSession = 0;         // the relay connection the map grid went out on
    int CapsSession = 0;           // the one the game's capabilities went out on
    int TmSession = 0;             // the one its TMs went out on
    int MusicSession = 0;          // and its music's settings (SyncMusic), the line as last sent
    std::string MusicSaid;
    int TeamFrames = 0, TeamSession = 0;    // when the party was last read, and sent on which connection
    std::vector<MpEffects::Mon> LastTeam;   // the party as last sent
    int Lead = 0;                           // its first Pokemon, as MpState::lead says it
    uint32_t EncounterPid = 0;              // the wild Pokemon last told to the relay (Nuzlocke)
    struct Fought                           // (a battle the bingo follows: FollowBattle)
    {
        bool on = false, seen = false, trainer = false, read = false; // (seen: its screen, the field gone)
        int balls = 0, away = 0;                                      // MpGame::BallsThrown as it began; frames off the field
        std::vector<MpEffects::Mon> team;                             // the party as it began
    };
    Fought Fight;
    static constexpr int BattleFrames = 90; // (off the field this long: a battle's screen, not a fade)
    std::mutex Mutex; // guards Cam, Self and HaveSelf
    MpCamera Cam;
    MpState Self;
    bool HaveSelf = false, Tried = false;
    std::string Code, LastStatus;
    std::string Pair; // the pair of versions this game races with (MpGame::Family)
    uint32_t StatusSince = 0;
    std::map<int, Smooth> Shown;
    std::map<int, std::deque<Smooth>> Trails; // each player's way, newest first, for their walking Pokemon (Behind)
    bool HaveFollowers = false;               // the walking Pokemon's sprites read (HeartGold, SoulSilver)
    bool OwnFollower = false;                 // and the player's own drawn too (Black 2, White 2: the game has none; the hack has)
    static constexpr int OwnId = -1;          // its way in Trails (the others' ids start at 1)
    Smooth Own;                               // where it was last drawn, for its steps
    int DepthTrust = 0, DepthLogs = 0;        // MakeHider: frames the world's depth is trusted for still; its lines in the log
    bool DepthTrusted = false;
    float DepthNearer = 0;                    // MakeHider: how much nearer than their feet the game draws its sprites
    int WheelSerial = 0;                            // the wheel drawn (MpWheel::serial)
    float WheelAngle = 0, WheelFrom = 0, WheelTo = 0; // its turn now, and from where to where (radians)
    static constexpr int WheelShowMs = 6000, WheelTurns = 8; // its result shown this long; the turns it makes
};
