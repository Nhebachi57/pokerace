// PokeRace: the link to the relay (pokerace/server.py) that shares where each player stands.
//
// One TCP connection, JSON one object per line (docs/multiplayer.md), on a thread of its own so
// a slow or lost network never holds up a frame: the emulation hands it the player's latest
// state and reads back the others'. The sockets themselves are in mp_net.cpp, because winsock2.h
// must not meet the windows.h that other parts of the frontend include.
#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

// Where a player is, as the games and the relay say it (the relay's STATE_FIELDS).
struct MpState
{
    int map = 0;              // the game's map (Gen 4: its map header)
    int x = 0, y = 0, z = 0;  // the tile
    int32_t fx = 0, fy = 0, fz = 0; // the position in the game's fixed point (1 tile = 16 * 4096)
    int dir = 0;              // facing: 0 up, 1 down, 2 left, 3 right
    int gender = 0;
    int mode = 0;             // walking, cycling, surfing...
    int field = 0;            // 1 while the overworld is up
    int mx = -1;              // the map matrix: 0 the outdoors (-1 not known for this game)
    int badges = -1;          // the badges won (-1 not known for this game)
    int money = -1;           // the money, in Pokedollars (-1 not known for this game)
    int playtime = -1;        // the save's play time, in seconds (-1 not known for this game)
    int league = -1;          // 1 once the Hall of Fame is entered: the race's finish line (-1 not known)
    int tp = -1;              // 1 where the game would let the player fly away (the Teleport malus; -1 not known)
    int progress = -1;        // how far the story is, 0 to 100 (the wheel's lean; -1 not known)
    int dex = -1;             // the Pokedex's species seen (the bingo's; -1 not known)
    int lead = 0;            // the party's first Pokemon, who follows in HeartGold and SoulSilver: its species,
                              // bit 11 shiny, 12 female, 13 to 17 its form (0: none, an egg or fainted)
    bool operator==(const MpState& o) const
    {
        return map == o.map && x == o.x && y == o.y && z == o.z && fx == o.fx && fy == o.fy && fz == o.fz &&
               dir == o.dir && gender == o.gender && mode == o.mode && field == o.field && mx == o.mx &&
               badges == o.badges && money == o.money && playtime == o.playtime && league == o.league && tp == o.tp &&
               progress == o.progress && dex == o.dex && lead == o.lead;
    }
    bool operator!=(const MpState& o) const { return !(*this == o); }
};

// The room's episode, as the relay last said it (pokerace/race.py): the game counts down from
// `leftMs` itself between two of them.
struct MpRace
{
    bool known = false;
    std::string state = "idle"; // idle, running, paused, over, or duel (this game's player duels: not held)
    std::string duel;           // who duels while the race waits ("SACHA VS OLGA"), or empty
    bool locked = false;        // the mutator's locks: no fast forward or save states, held without the relay
    int run = 0;                // the relay's number for this race: the game's auto-save is this race's only
    int clock = 0;              // the organiser's local time when heard, in seconds as if UTC (0: each their own)
    int speed = 1;              // the mutator's speed: every game this many times faster (the Turbo on top)
    int episode = 0;
    int leftMs = 0, totalMs = 0;
    uint32_t heardMs = 0;  // MpLink::NowMs() when it came
    bool gameOver = false; // the camp's Pokemon all dead (pokerace/camps.py): held under its banner
    std::vector<std::string> recap; // an episode over: what mattered in it (pokerace: Hub._recap_for)
};

// Something the relay asks the game to do (pokerace/effects.py; applied by mp_effects.h).
struct MpEffect
{
    int id = 0;
    std::string kind, hud; // hud: what the game shows when it is done
    std::string hint;      // and below it, what it does in a line (effects.py: explained)
    std::string src;       // and under that, who or what sent it (a rival, the wheel, a tile: Hub._effects)
    int amount = 0, item = 0, count = 0, factor = 0, secs = 0;
    uint32_t pid = 0; // "ko": the personality of the Pokemon the rules knock out
    int keys = 0;     // "lock": the DS keys that do nothing for a while (1 A, 2 B, ...)
    // A random event that changes the game's rules (pokerace/episodes.py, MOD_KINDS): its factor in
    // hundredths (130: x1.3), the wild Pokemon's mode ("rare", "type", "any") with a type (0 to 16)
    // or one in `every`, a weather ("rain", "sun", "sand"), the Gym Leaders only; "givemon"'s Pokemon.
    int pct = 100, type = 0, every = 0, leaders = 0, species = 0, level = 0;
    std::string mode, weather;
    // "rare" and the "wildspecies" of mode "rare": the organiser's rare Pokemon for this game
    // (pokerace/games.py RARES, server.Hub.rares_of); none from a relay of before: the game's own.
    std::vector<uint16_t> rares;
    // "shiny" owed by a Soul-Link teammate's (server.py, Hub._owe_shiny): its zone's maps only.
    std::vector<uint16_t> maps;
};

// The music's settings the player's page asks for (pokerace/server.py, "/player/music"); -1: unchanged.
struct MpMusic
{
    int normal = -1; // the music at normal speed while the game runs faster (main.cpp's ffMusic)
    int off = -1;
    int volume = -1; // 0 to 100
};

// The wheel turning for this player (pokerace/server.py, Hub.wheel), drawn by multiplayer.h: its
// slices with a chance, the one it stops on, and when.
struct MpWheel
{
    struct Slot
    {
        bool bonus = false;
        int share = 0;     // its part of the wheel, in thousandths
        std::string label; // the prize, in the overlay's font
    };
    std::vector<Slot> slots;
    int result = 0;       // the slot it stops on
    int secs = 0;         // how long it turns (0: stopped at once)
    bool joker = false;   // a malus the player's Joker may still turn again, from their page
    int serial = 0;       // counts the wheels heard: a new one turns
    uint32_t heardMs = 0; // MpLink::NowMs() when it came
};

// A game sends where its player is every this many frames shown while it changes
// (MpLink::SetState): 15 times a second, whatever the game's speed.
constexpr int MpSendEveryFrames = 4;

// A position heard from a player, at the time on this computer's clock it stands for (MpPeer::Heard).
struct MpSample
{
    double ms = 0;
    int32_t fx = 0, fy = 0, fz = 0;
    int dir = 0, map = 0;
};

struct MpPeer
{
    int id = 0;
    int colour = 0; // theirs for the whole race, the relay's choice (multiplayer.h Colours, the pages' too)
    std::string name, game;
    MpState state;
    bool hasState = false;
    uint32_t heardMs = 0; // MpLink::NowMs() when it last moved
    std::array<MpSample, 8> trail {}; // its last positions, oldest first, for drawing it walk (Where)
    int trailSize = 0;

    static constexpr double BeatMs = MpSendEveryFrames * 1000.0 / 60;
    // Further than this it jumps (a warp), it does not walk: 6 tiles, more than a bike goes in a
    // beat of fast forward (four frames in one).
    static constexpr int64_t SnapUnits = 6 * 16 * 4096;
    double delayMs = NAN; // its clock to ours: the network's usual delay plus the clocks' difference (none yet)

    // A position heard at `now` (MpLink::ClockMs), taken at `sentMs` by the sender's own clock (-1
    // from a relay that does not pass that on). The network delays each by its own amount: its
    // time here is when it was taken plus the usual delay, so those jolts do not show. Without the
    // sender's clock, the times go by the beat it sends on, pulled a little towards when they came.
    void Heard(const MpState& s, double now, double sentMs)
    {
        MpSample at { now, s.fx, s.fy, s.fz, s.dir, s.map };
        if (trailSize && trail[trailSize - 1].map != s.map) trailSize = 0; // (another map: nothing to walk from)
        if (sentMs >= 0)
        {
            const double delay = now - sentMs;
            // (Far from the usual: the first, or the sender's clock went round or its game restarted.)
            delayMs = std::fabs(delay - delayMs) < 250 ? delayMs + (delay - delayMs) * 0.05 : delay;
            at.ms = sentMs + delayMs;
        }
        else if (trailSize)
        {
            const double last = trail[trailSize - 1].ms;
            const double due = last + std::max(1.0, std::round((now - last) / BeatMs)) * BeatMs;
            if (std::fabs(now - due) < 250) at.ms = due + (now - due) * 0.05;
        }
        // Only changes are sent: after a gap it stood still, where it was, until a beat before.
        if (trailSize && at.ms - trail[trailSize - 1].ms > 3 * BeatMs)
        {
            MpSample still = trail[trailSize - 1];
            still.ms = at.ms - BeatMs;
            Push(still);
        }
        Push(at);
    }

    // Where it was at `ms` (MpLink::ClockMs): on a straight line between the two positions heard
    // around then, or the nearest one. False before anything is heard.
    bool Where(double ms, int32_t& fx, int32_t& fy, int32_t& fz, int& dir) const
    {
        if (!trailSize) return false;
        int next = 0;
        while (next < trailSize && trail[next].ms <= ms) next++;
        const MpSample& a = trail[std::max(0, next - 1)];
        fx = a.fx, fy = a.fy, fz = a.fz, dir = a.dir;
        if (next == 0 || next == trailSize) return true;
        const MpSample& b = trail[next];
        if (std::llabs((int64_t)b.fx - a.fx) > SnapUnits || std::llabs((int64_t)b.fz - a.fz) > SnapUnits) return true;
        const double t = (ms - a.ms) / (b.ms - a.ms);
        fx = (int32_t)std::lround(a.fx + ((double)b.fx - a.fx) * t);
        fy = (int32_t)std::lround(a.fy + ((double)b.fy - a.fy) * t);
        fz = (int32_t)std::lround(a.fz + ((double)b.fz - a.fz) * t);
        return true;
    }

private:
    void Push(const MpSample& s)
    {
        if (trailSize == (int)trail.size())
        {
            std::move(trail.begin() + 1, trail.end(), trail.begin());
            trailSize--;
        }
        trail[trailSize++] = s;
    }
};

// A line of the compass (pokerace/server.py, Hub._compass): a player the game shows, or the
// Soul-Link teammate, so many tiles of the outdoors away from where each was last outside (x east,
// z south), and the leash's most for the teammate (0 for the others).
struct MpCompassRow
{
    std::string name;
    int dx = 0, dz = 0, most = 0;
};

// A row of what is under way for this player (pokerace/underway.py): 'b' a bonus, 'm' a malus, 'i'
// to know, and its words in the overlay's font.
struct MpNowRow
{
    char kind = 'i';
    std::string text;
};

// A player's ping to the relay, as the relay timed it (pokerace/server.py, Hub._pings), in ms.
struct MpPingRow
{
    int id = 0;
    std::string name;
    int ms = 0;
};

class MpLink
{
public:
    ~MpLink() { Stop(); }

    // Connects (and reconnects after a drop) until Stop. `game`: the ROM's four-letter code;
    // `password`: the relay's, if it has one (empty otherwise).
    void Start(const std::string& host, int port, const std::string& room, const std::string& name,
               const std::string& game, const std::string& password);
    void Stop();

    // The player's state, every emulated frame (`shown`: the frame the screen shows). The link
    // sends the one of every MpSendEveryFrames-th frame shown when it changed (the others draw
    // them on that beat), and the latest every 2 s anyway (and nothing before the first one, so
    // the others never see a player at map 0).
    void SetState(const MpState& s, bool shown)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        Mine = s;
        MineMs = ClockMs();
        HaveMine = true;
        if (shown && ShownFrames++ % MpSendEveryFrames == 0)
        {
            OnBeat = s;
            OnBeatMs = MineMs;
            Beats++;
        }
    }
    std::map<int, MpPeer> Peers()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return Others;
    }
    MpRace Race()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return RaceState;
    }
    MpWheel Wheel()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return WheelState;
    }
    std::vector<MpCompassRow> Compass()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return CompassRows;
    }
    // (Kept while the link is lost: the relay sends them again when it comes back.)
    std::vector<MpNowRow> Now()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return NowRows;
    }
    // (Empty while the link is lost.)
    std::vector<MpPingRow> Pings()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return PingRows;
    }
    // Whether the relay says a catch is possible where the player is (its "catch": a Nuzlocke's
    // zone done says no), for the wheel's rare encounter (MpGame::EnteredWildMon).
    bool CatchHere() const { return CatchHereFlag; }
    // The relay's latest list of the others' friend codes ("palpad", for MpPalPad) and how many
    // it has sent, so a game writes each list once.
    int PalPad(std::string& text)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        text = PalPadText;
        return PalPadCount;
    }
    // The next effect the relay sent, if any.
    bool PopEffect(MpEffect& e)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        if (Incoming.empty()) return false;
        e = Incoming.front();
        Incoming.erase(Incoming.begin());
        return true;
    }
    // The music's settings the player's page last asked for, if it asked since.
    bool PopMusic(MpMusic& m)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        if (!MusicAsked) return false;
        m = MusicAsk;
        MusicAsked = false;
        return true;
    }
    // A line for the relay (a JSON object and its newline), sent by the link's thread.
    void Send(const std::string& line)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        if (Outbox.size() < 64) Outbox.push_back(line);
    }
    // Counts the connections made: a new one wants what is sent once (the map grid) again.
    int SessionCount() const { return Sessions.load(); }
    // A line for the corner of the screen: connecting, the room, or what went wrong.
    std::string Status()
    {
        std::lock_guard<std::mutex> lock(Mutex);
        return StatusText;
    }
    int MyId() const { return Id.load(); }

    static uint32_t NowMs();
    static double ClockMs(); // the same clock in fractions of a millisecond, without NowMs's wrap (MpPeer's trail)

    // A flat JSON object's numbers and strings (nested values are skipped): what the relay sends.
    // False when the line is not such an object. Public for the tests.
    static bool ParseFlat(const std::string& line, std::map<std::string, long long>& nums,
                          std::map<std::string, std::string>& strs);

private:
    void Run();
    bool Session(); // one connection, until it drops (false) or Stop (true)
    void Handle(const std::string& line);
    void SetStatus(const std::string& s)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        StatusText = s;
    }

    std::string Host, Room, Name, Game, Password;
    int Port = 0;
    std::thread Thread;
    std::atomic<bool> Quit { false };
    std::atomic<int> Id { 0 };
    std::atomic<bool> Refused { false }; // the relay said no (a full room, a name taken...)
    std::atomic<int> Sessions { 0 };
    std::mutex Mutex; // guards Mine to Beats, Others, RaceState, WheelState, CompassRows, NowRows, PingRows, Incoming, MusicAsk, Outbox, StatusText, PalPadText/Count
    MpState Mine;
    bool HaveMine = false;
    MpState OnBeat;           // the state of the latest MpSendEveryFrames-th frame shown
    double MineMs = 0, OnBeatMs = 0; // when they were taken (ClockMs), sent with them (MpPeer::Heard)
    uint32_t ShownFrames = 0; // the frames shown (fast forward and the race's speed run several a frame)
    uint32_t Beats = 0;       // counts the OnBeat states
    std::map<int, MpPeer> Others;
    MpRace RaceState;
    MpWheel WheelState;
    std::vector<MpCompassRow> CompassRows;
    std::vector<MpNowRow> NowRows;
    std::vector<MpPingRow> PingRows;
    std::atomic<bool> CatchHereFlag { true };
    std::string PalPadText;
    int PalPadCount = 0;
    std::vector<MpEffect> Incoming;
    MpMusic MusicAsk;
    bool MusicAsked = false;
    std::vector<std::string> Outbox;
    std::string StatusText;
    intptr_t Sock = -1;
};
