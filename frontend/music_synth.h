#pragma once
// A copy of the DS's sound driver (Nitro Composer, which the games run on the ARM7) playing
// music sequences from the ROM's sound archive at the real clock's pace, for the music at normal
// speed while the game runs faster (music_mirror.h). Players, tracks and the 16 channels with
// their envelopes, LFO and sweep, as the driver steps them every 5.2 ms, then each channel's
// samples as the sound hardware makes them, at 48 kHz.
//
// Ported from the decompiled driver (pret/pokediamond, arm7/lib/src: SND_seq.c,
// SND_exChannel.c, SND_bank.c, SND_util.c). The players and tracks keep the driver's fields,
// so that a game's own state can be copied in mid-song. Channel locks, direct PCM instruments
// and sound capture are left out: the games' music does not use them.

#include "music_sdat.h"

#include <algorithm>
#include <array>
#include <cmath>

namespace Music
{

constexpr int ChannelCount = 16, PlayerCount = 16, TracksPerPlayer = 16, CallDepth = 3;
constexpr double OutRate = 48000.0;
constexpr double SamplesPerTick = OutRate * 64.0 * 2728.0 / 33513982.0; // the driver's alarm, ~5.2 ms
constexpr double HwClock = 33513982.0 / 2; // the sound channels' timers

// SNDi_DecibelSquareTable: a 0-127 level (volume, expression, velocity) in 0.1 dB, squared.
inline int DecibelSquare(int x)
{
    static const auto table = [] {
        std::array<int16_t, 128> t{};
        t[0] = -32768;
        t[1] = -722;
        for (int i = 2; i < 128; i++) t[i] = (int16_t)std::lround(400.0 * std::log10(i / 127.0));
        return t;
    }();
    return table[x & 0x80 ? 0x7F : x];
}

struct LfoParam
{
    uint8_t target = 0, speed = 16, depth = 0, range = 1;
    uint16_t delay = 0;
};

struct Channel
{
    bool active = false, start = false, autoSweep = true;
    int type = 0; // 0 PCM, 1 PSG (square waves), 2 noise
    int envStatus = 0; // attack, decay, sustain, release
    uint8_t panRange = 127, rootKey = 60, midiKey = 60, velocity = 127;
    int8_t initPan = 0, userPan = 0;
    int16_t userDecay = 0, userDecay2 = 0, userPitch = 0, sweepPitch = 0;
    int32_t envAttenuation = 0, sweepCounter = 0, sweepLength = 0, length = 0;
    uint8_t envAttack = 0, envSustain = 0, priority = 0, pan = 64;
    uint16_t envDecay = 0, envRelease = 0, volume = 0, timer = 0, waveTimer = 0;
    LfoParam lfo;
    uint16_t lfoDelayCounter = 0, lfoCounter = 0;
    int duty = 0;
    const Wave* wave = nullptr;
    int track = -1;          // its track (player * 16 + slot), the driver's callback; -1: freed
    uint32_t linked = 0;     // when it joined its track: the newest is the head of its list
    // The sound hardware: playing, position (in samples or steps), the noise generator.
    bool hw = false;
    double pos = 0;
    uint32_t noise = 0x7FFF;
    int64_t noiseSteps = 0;
    int16_t noiseOut = 0;
    float gainL = 0, gainR = 0;
};

struct Track
{
    bool has = false;     // allocated to its player (the driver's tracks[] entry)
    bool started = false; // has a position (the driver's cur != NULL)
    bool noteWait = true, muted = false, tie = false, noteFinishWait = false, portamento = false, cmp = true, channelMaskOn = false;
    uint8_t panRange = 127, volume = 127, expression = 127, bendRange = 2;
    uint16_t program = 0;
    int8_t pitchBend = 0, pan = 0, extPan = 0, transpose = 0;
    int16_t extFader = 0, extPitch = 0, sweepPitch = 0;
    uint8_t envAttack = 255, envDecay = 255, envSustain = 255, envRelease = 255, priority = 64;
    uint8_t portamentoKey = 60, portamentoTime = 0;
    LfoParam mod;
    uint16_t channelMask = 0xFFFF;
    int32_t wait = 0;
    uint32_t cur = 0, callStack[CallDepth] = {};
    uint8_t loopCount[CallDepth] = {}, callDepth = 0;
};

struct Player
{
    bool active = false, prepared = false, paused = false;
    uint8_t prio = 64, volume = 127;
    int16_t extFader = 0;
    uint16_t tempo = 120, tempoRatio = 256, tempoCounter = 240;
    Track tracks[TracksPerPlayer];
    int16_t vars[16] = {};
    int seq = -1;
    const uint8_t* data = nullptr;
    uint32_t dataSize = 0;
    const uint8_t* bank = nullptr;
    uint32_t bankSize = 0;
    uint16_t arcs[4] = { 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF };
};

class Synth
{
public:
    explicit Synth(Sdat& sdat) : Arc(sdat) {}

    Player Players[PlayerCount];
    Channel Channels[ChannelCount];

    bool AnyActive() const
    {
        for (const Player& p : Players)
            if (p.active) return true;
        for (const Channel& c : Channels)
            if (c.hw) return true;
        return false;
    }

    // Player p set up for a sequence of the archive, stopped and reset (PlayerInit), its
    // tracks unallocated. False if the archive lacks its data.
    bool Load(int p, int seq)
    {
        Player& ply = Players[p];
        if (ply.active) PlayerStop(p);
        if (seq < 0 || seq >= (int)Arc.Seqs.size()) return false;
        ply.data = Arc.SeqData(seq, ply.dataSize);
        ply.bank = Arc.Bank(Arc.Seqs[seq].bank, ply.bankSize, ply.arcs);
        ply.seq = seq;
        ply.paused = ply.prepared = false;
        ply.tempo = 120;
        ply.tempoRatio = 256;
        ply.tempoCounter = 240;
        ply.volume = 127;
        ply.extFader = 0;
        ply.prio = 64;
        for (Track& t : ply.tracks) t = Track();
        for (int16_t& v : ply.vars) v = -1;
        return ply.data && ply.bank;
    }

    // SND_PrepareSeq and SND_StartPreparedSeq: from the sequence's start (Load first).
    void Start(int p)
    {
        Player& ply = Players[p];
        Track& t0 = ply.tracks[0];
        TrackInit(t0);
        t0.started = true;
        t0.cur = 0;
        // (Its first command may allocate the other tracks: 0xFE and a mask of them.)
        if (Read(ply, 0) == 0xFE)
        {
            t0.cur = 1;
            const uint16_t mask = ReadU16(ply, t0);
            int slot = 1;
            for (uint16_t m = mask >> 1; m; m >>= 1, slot++)
                if (m & 1) TrackInit(ply.tracks[slot]);
        }
        ply.active = ply.prepared = true;
    }

    void Stop(int p)
    {
        if (Players[p].active) PlayerStop(p);
    }

    // SND_PauseSeq: a paused player's notes end at once.
    void Pause(int p, bool on)
    {
        Player& ply = Players[p];
        if (ply.paused == on) return;
        ply.paused = on;
        if (on)
            for (int s = 0; s < TracksPerPlayer; s++)
                if (ply.tracks[s].has)
                {
                    TrackReleaseChannels(p, s, 127);
                    TrackFreeChannels(p * TracksPerPlayer + s);
                }
    }

    // SND_SetTrackMute's "mute and release".
    void Mute(int p, int slot, bool on)
    {
        Track& t = Players[p].tracks[slot];
        if (!t.has || t.muted == on) return;
        t.muted = on;
        if (on) TrackReleaseChannels(p, slot, -1);
    }

    // n stereo samples (interleaved) of the players' music added into out.
    void Render(int16_t* out, int n)
    {
        if (!AnyActive())
        {
            TickLeft = 0;
            return;
        }
        for (int i = 0; i < n;)
        {
            if (TickLeft <= 0)
            {
                Tick();
                TickLeft += SamplesPerTick;
            }
            const int m = std::min(n - i, (int)std::ceil(TickLeft));
            Mix(out + 2 * i, m);
            i += m;
            TickLeft -= m;
        }
    }

private:
    Sdat& Arc;
    int16_t GlobalVars[16] = { -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1 };
    uint32_t Random = 0x12345678;
    uint32_t LinkCount = 0;
    double TickLeft = 0;

    uint16_t CalcRandom()
    {
        Random = Random * 1664525u + 1013904223u;
        return (uint16_t)(Random >> 16);
    }

    // ---- The driver's tick (SndThread): sequences, then channels.

    void Tick()
    {
        for (int p = 0; p < PlayerCount; p++)
        {
            Player& ply = Players[p];
            if (!ply.active || !ply.prepared) continue;
            if (!ply.paused) PlayerSeqMain(p);
            if (ply.active)
                for (int s = 0; s < TracksPerPlayer; s++)
                    if (ply.tracks[s].has) TrackUpdateChannel(p, s, true);
        }
        ChannelsMain();
        CalcRandom();
    }

    // ---- Sequences (SND_seq.c).

    static void TrackInit(Track& t)
    {
        t = Track();
        t.has = true;
    }

    uint8_t Read(const Player& ply, uint32_t at) const { return at < ply.dataSize ? ply.data[at] : 0xFF; }
    uint8_t ReadU8(const Player& ply, Track& t) { return Read(ply, t.cur++); }
    uint16_t ReadU16(const Player& ply, Track& t)
    {
        const int lo = ReadU8(ply, t);
        return (uint16_t)(lo | ReadU8(ply, t) << 8);
    }
    uint32_t ReadU24(const Player& ply, Track& t)
    {
        const uint32_t lo = ReadU16(ply, t);
        return lo | (uint32_t)ReadU8(ply, t) << 16;
    }
    int ReadVLV(const Player& ply, Track& t)
    {
        int v = 0, b, guard = 0;
        do
        {
            b = ReadU8(ply, t);
            v = v << 7 | (b & 0x7F);
        } while ((b & 0x80) && ++guard < 4);
        return v;
    }

    int16_t* Var(Player& ply, int n)
    {
        if (n < 16) return &ply.vars[n];
        if (n < 32) return &GlobalVars[n - 16];
        return nullptr;
    }

    enum { ValU8, ValU16, ValVLV, ValRandom, ValVar };

    int ParseValue(Player& ply, Track& t, int type)
    {
        switch (type)
        {
        case ValU8: return ReadU8(ply, t);
        case ValU16: return ReadU16(ply, t);
        case ValVLV: return ReadVLV(ply, t);
        case ValVar:
        {
            const int16_t* v = Var(ply, ReadU8(ply, t));
            return v ? *v : 0;
        }
        case ValRandom:
        {
            const int lo = (int16_t)ReadU16(ply, t);
            const int hi = (int16_t)ReadU16(ply, t);
            return lo + ((CalcRandom() * (hi - lo + 1)) >> 16);
        }
        }
        return 0;
    }

    void PlayerSeqMain(int p)
    {
        Player& ply = Players[p];
        int ticks = 0;
        while (ply.tempoCounter >= 240)
        {
            ply.tempoCounter -= 240;
            ticks++;
        }
        for (int i = 0; i < ticks; i++)
            if (PlayerStepTicks(p, true))
            {
                PlayerStop(p);
                break;
            }
        ply.tempoCounter = (uint16_t)(ply.tempoCounter + ((ply.tempo * ply.tempoRatio) >> 8));
    }

    // One tick of every track; true when none is playing any more.
    bool PlayerStepTicks(int p, bool playNotes)
    {
        bool playing = false;
        for (int s = 0; s < TracksPerPlayer; s++)
        {
            Track& t = Players[p].tracks[s];
            if (!t.has || !t.started) continue;
            if (TrackStepTicks(p, s, playNotes) < 0) PlayerStopTrack(p, s);
            else playing = true;
        }
        return !playing;
    }

    void PlayerStopTrack(int p, int s)
    {
        Track& t = Players[p].tracks[s];
        if (!t.has) return;
        TrackReleaseChannels(p, s, -1);
        TrackFreeChannels(p * TracksPerPlayer + s);
        t.has = t.started = false;
    }

    void PlayerStop(int p)
    {
        for (int s = 0; s < TracksPerPlayer; s++) PlayerStopTrack(p, s);
        Players[p].active = false;
    }

    // The newest channel of a track (the head of the driver's list), -1 if none.
    int TrackHead(int id) const
    {
        int best = -1;
        for (int c = 0; c < ChannelCount; c++)
            if (Channels[c].track == id && (best < 0 || Channels[c].linked > Channels[best].linked)) best = c;
        return best;
    }

    void TrackReleaseChannels(int p, int s, int release)
    {
        TrackUpdateChannel(p, s, false);
        const int id = p * TracksPerPlayer + s;
        for (Channel& c : Channels)
            if (c.track == id && c.active)
            {
                if (release >= 0) c.envRelease = DecayCoeff(release & 0xFF);
                c.priority = 1;
                c.envStatus = 3;
            }
    }

    void TrackFreeChannels(int id)
    {
        for (Channel& c : Channels)
            if (c.track == id) c.track = -1;
    }

    void TrackUpdateChannel(int p, int s, bool release)
    {
        const Player& ply = Players[p];
        const Track& t = ply.tracks[s];
        int vol = DecibelSquare(t.volume) + DecibelSquare(t.expression) + DecibelSquare(ply.volume);
        int fader = t.extFader + ply.extFader;
        const int pitch = ((t.pitchBend * (t.bendRange << 6)) >> 7) + t.extPitch;
        int pan = t.pan;
        if (t.panRange != 127) pan = (pan * t.panRange + 0x40) >> 7;
        pan = std::clamp(pan + t.extPan, -128, 127);
        vol = std::max(vol, -0x8000);
        fader = std::max(fader, -0x8000);
        const int id = p * TracksPerPlayer + s;
        for (Channel& c : Channels)
        {
            if (c.track != id) continue;
            c.userDecay2 = (int16_t)fader;
            if (c.envStatus == 3) continue;
            c.userDecay = (int16_t)vol;
            c.userPitch = (int16_t)pitch;
            c.userPan = (int8_t)pan;
            c.panRange = t.panRange;
            c.lfo = t.mod;
            if (c.length == 0 && release)
            {
                c.priority = 1;
                c.envStatus = 3;
            }
        }
    }

    // SND_ReadInstData: the instrument for a program and key (type 0 if none). Its 10 bytes
    // of parameters: wave index, wave archive, root key, attack, decay, sustain, release, pan.
    int ReadInst(const Player& ply, int program, int key, const uint8_t*& param) const
    {
        const uint8_t* b = ply.bank;
        if (!b || ply.bankSize < 0x3C || program < 0 || (uint32_t)program >= U32(b + 0x38)) return 0;
        if (0x3C + 4 * (uint64_t)program + 4 > ply.bankSize) return 0;
        const uint32_t off = U32(b + 0x3C + 4 * program);
        const int type = off & 0xFF;
        const uint32_t o = off >> 8;
        auto fits = [&](uint64_t at) { return at + 10 <= ply.bankSize; };
        if (type >= 1 && type <= 5)
        {
            if (!fits(o)) return 0;
            param = b + o;
            return type;
        }
        if (type == 16) // drum set: min key, max key, then one instrument a key
        {
            if (o + 2 > ply.bankSize || key < b[o] || key > b[o + 1]) return 0;
            const uint64_t at = o + 2 + 12 * (uint64_t)(key - b[o]);
            if (!fits(at + 2)) return 0;
            param = b + at + 2;
            return b[at];
        }
        if (type == 17) // key split: 8 highest keys, then their instruments
        {
            if (o + 8 > ply.bankSize) return 0;
            int i = 0;
            while (key > b[o + i])
                if (++i >= 8) return 0;
            const uint64_t at = o + 8 + 12 * (uint64_t)i;
            if (!fits(at + 2)) return 0;
            param = b + at + 2;
            return b[at];
        }
        return 0;
    }

    void TrackPlayNote(int p, int s, int key, int velocity, int length)
    {
        Player& ply = Players[p];
        Track& t = ply.tracks[s];
        const int id = p * TracksPerPlayer + s;
        int c = -1;
        if (t.tie)
        {
            c = TrackHead(id);
            if (c >= 0)
            {
                Channels[c].midiKey = (uint8_t)key;
                Channels[c].velocity = (uint8_t)velocity;
            }
        }
        if (c < 0)
        {
            const uint8_t* inst = nullptr;
            const int type = ReadInst(ply, t.program, key, inst);
            uint32_t allowed;
            switch (type)
            {
            case 1: case 4: allowed = 0xFFFF; break;
            case 2: allowed = 0x3F00; break;
            case 3: allowed = 0xC000; break;
            default: return;
            }
            allowed &= t.channelMask;
            c = Alloc(allowed, ply.prio + t.priority, id);
            if (c < 0) return;
            if (!NoteOn(ply, Channels[c], key, velocity, t.tie ? -1 : length, type, inst))
            {
                Channels[c].priority = 0;
                Channels[c].track = -1;
                return;
            }
        }
        Channel& ch = Channels[c];
        if (t.envAttack != 0xFF) SetAttack(ch, t.envAttack);
        if (t.envDecay != 0xFF) ch.envDecay = DecayCoeff(t.envDecay);
        if (t.envSustain != 0xFF) ch.envSustain = t.envSustain;
        if (t.envRelease != 0xFF) ch.envRelease = DecayCoeff(t.envRelease);
        ch.sweepPitch = t.sweepPitch;
        if (t.portamento) ch.sweepPitch = (int16_t)(ch.sweepPitch + ((t.portamentoKey - key) << 6));
        if (t.portamentoTime == 0)
        {
            ch.sweepLength = length;
            ch.autoSweep = false;
        }
        else ch.sweepLength = (t.portamentoTime * t.portamentoTime * std::abs((int)ch.sweepPitch)) >> 11;
        ch.sweepCounter = 0;
    }

    // One tick of a track: its channels' lengths, then its commands until it waits. -1: ended.
    int TrackStepTicks(int p, int s, bool playNotes)
    {
        Player& ply = Players[p];
        Track& t = ply.tracks[s];
        const int id = p * TracksPerPlayer + s;
        for (Channel& c : Channels)
        {
            if (c.track != id) continue;
            if (c.length > 0) c.length--;
            if (!c.autoSweep && c.sweepCounter < c.sweepLength) c.sweepCounter++;
        }
        if (t.noteFinishWait)
        {
            if (TrackHead(id) >= 0) return 0;
            t.noteFinishWait = false;
        }
        if (t.wait > 0 && --t.wait > 0) return 0;
        // (A broken sequence cannot hang the sound: at most this many commands a tick.)
        for (int guard = 0; t.wait == 0 && !t.noteFinishWait; guard++)
        {
            if (guard > 10000) return -1;
            bool special = false, run = true;
            int valueType = ValU8;
            uint8_t cmd = ReadU8(ply, t);
            if (cmd == 0xA2)
            {
                cmd = ReadU8(ply, t);
                run = t.cmp;
            }
            if (cmd == 0xA0)
            {
                cmd = ReadU8(ply, t);
                valueType = ValRandom;
                special = true;
            }
            if (cmd == 0xA1)
            {
                cmd = ReadU8(ply, t);
                valueType = ValVar;
                special = true;
            }
            if (!(cmd & 0x80))
            {
                const int velocity = ReadU8(ply, t);
                const int length = ParseValue(ply, t, special ? valueType : ValVLV);
                const int key = std::clamp(cmd + t.transpose, 0, 127);
                if (!run) continue;
                if (!t.muted && playNotes) TrackPlayNote(p, s, key, velocity, length > 0 ? length : -1);
                t.portamentoKey = (uint8_t)key;
                if (t.noteWait)
                {
                    t.wait = length;
                    if (length == 0) t.noteFinishWait = true;
                }
                continue;
            }
            switch (cmd & 0xF0)
            {
            case 0x80:
            {
                const int par = ParseValue(ply, t, special ? valueType : ValVLV);
                if (!run) break;
                if (cmd == 0x80) t.wait = par;
                else if (cmd == 0x81 && par < 0x10000) t.program = (uint16_t)par;
                break;
            }
            case 0x90:
                if (cmd == 0x93) // open track: slot, offset
                {
                    const int slot = ReadU8(ply, t);
                    const uint32_t off = ReadU24(ply, t);
                    if (!run || slot >= TracksPerPlayer || slot == s) break;
                    Track& nt = ply.tracks[slot];
                    if (!nt.has) break;
                    TrackReleaseChannels(p, slot, -1);
                    TrackFreeChannels(p * TracksPerPlayer + slot);
                    nt.started = true;
                    nt.cur = off;
                }
                else if (cmd == 0x94) // jump
                {
                    const uint32_t off = ReadU24(ply, t);
                    if (run) t.cur = off;
                }
                else if (cmd == 0x95) // call
                {
                    const uint32_t off = ReadU24(ply, t);
                    if (run && t.callDepth < CallDepth)
                    {
                        t.callStack[t.callDepth++] = t.cur;
                        t.cur = off;
                    }
                }
                break;
            case 0xC0:
            case 0xD0:
            {
                const uint8_t par = (uint8_t)ParseValue(ply, t, special ? valueType : ValU8);
                if (!run) break;
                switch (cmd)
                {
                case 0xC0: t.pan = (int8_t)(par - 0x40); break;
                case 0xC1: t.volume = par; break;
                case 0xC2: ply.volume = par; break;
                case 0xC3: t.transpose = (int8_t)par; break;
                case 0xC4: t.pitchBend = (int8_t)par; break;
                case 0xC5: t.bendRange = par; break;
                case 0xC6: t.priority = par; break;
                case 0xC7: t.noteWait = par != 0; break;
                case 0xC8:
                    t.tie = par != 0;
                    TrackReleaseChannels(p, s, -1);
                    TrackFreeChannels(id);
                    break;
                case 0xC9:
                    t.portamentoKey = (uint8_t)(par + t.transpose);
                    t.portamento = true;
                    break;
                case 0xCA: t.mod.depth = par; break;
                case 0xCB: t.mod.speed = par; break;
                case 0xCC: t.mod.target = par; break;
                case 0xCD: t.mod.range = par; break;
                case 0xCE: t.portamento = par != 0; break;
                case 0xCF: t.portamentoTime = par; break;
                case 0xD0: t.envAttack = par; break;
                case 0xD1: t.envDecay = par; break;
                case 0xD2: t.envSustain = par; break;
                case 0xD3: t.envRelease = par; break;
                case 0xD4: // loop start
                    if (t.callDepth < CallDepth)
                    {
                        t.callStack[t.callDepth] = t.cur;
                        t.loopCount[t.callDepth++] = par;
                    }
                    break;
                case 0xD5: t.expression = par; break;
                case 0xD7: // mute: 0 off, 1 on, 2 on and release, 3 on and stop
                    if (par > 3) break;
                    t.muted = par != 0;
                    if (par >= 2) TrackReleaseChannels(p, s, par == 3 ? 127 : -1);
                    if (par == 3) TrackFreeChannels(id);
                    break;
                }
                break;
            }
            case 0xE0:
            {
                const int16_t par = (int16_t)ParseValue(ply, t, special ? valueType : ValU16);
                if (!run) break;
                if (cmd == 0xE3) t.sweepPitch = par;
                else if (cmd == 0xE1) ply.tempo = (uint16_t)par;
                else if (cmd == 0xE0) t.mod.delay = (uint16_t)par;
                break;
            }
            case 0xB0: // variables
            {
                const int n = ReadU8(ply, t);
                const int16_t par = (int16_t)ParseValue(ply, t, special ? valueType : ValU16);
                int16_t* v = Var(ply, n);
                if (!run || !v) break;
                switch (cmd)
                {
                case 0xB0: *v = par; break;
                case 0xB1: *v = (int16_t)(*v + par); break;
                case 0xB2: *v = (int16_t)(*v - par); break;
                case 0xB3: *v = (int16_t)(*v * par); break;
                case 0xB4: if (par) *v = (int16_t)(*v / par); break;
                case 0xB5:
                {
                    const int s = std::clamp((int)par, -15, 15); // a malformed shift stays defined
                    *v = (int16_t)(s >= 0 ? (int32_t)((uint32_t)(int32_t)*v << s) : *v >> -s);
                    break;
                }
                case 0xB6:
                {
                    const int r = (CalcRandom() * (std::abs((int)par) + 1)) >> 16;
                    *v = (int16_t)(par < 0 ? -r : r);
                    break;
                }
                case 0xB8: t.cmp = *v == par; break;
                case 0xB9: t.cmp = *v >= par; break;
                case 0xBA: t.cmp = *v > par; break;
                case 0xBB: t.cmp = *v <= par; break;
                case 0xBC: t.cmp = *v < par; break;
                case 0xBD: t.cmp = *v != par; break;
                }
                break;
            }
            case 0xF0:
                if (!run) break;
                if (cmd == 0xFD) // return
                {
                    if (t.callDepth) t.cur = t.callStack[--t.callDepth];
                }
                else if (cmd == 0xFC) // loop end
                {
                    if (!t.callDepth) break;
                    uint8_t count = t.loopCount[t.callDepth - 1];
                    if (count && --count == 0)
                    {
                        t.callDepth--;
                        break;
                    }
                    t.loopCount[t.callDepth - 1] = count;
                    t.cur = t.callStack[t.callDepth - 1];
                }
                else if (cmd == 0xFF) return -1;
                break;
            }
        }
        return 0;
    }

    // ---- Channels (SND_exChannel.c, SND_bank.c, SND_util.c).

    static uint16_t DecayCoeff(int v)
    {
        if (v == 127) return 0xFFFF;
        if (v == 126) return 0x3C00;
        if (v < 50) return (uint16_t)(v * 2 + 1);
        return (uint16_t)(0x1E00 / (126 - v));
    }

    static void SetAttack(Channel& c, int attack)
    {
        static const uint8_t table[19] = { 0, 1, 5, 14, 26, 38, 51, 63, 73, 84, 92, 100, 109, 116, 123, 127, 132, 137, 143 };
        c.envAttack = attack < 109 ? (uint8_t)(255 - attack) : table[127 - std::min(attack, 127)];
    }

    // SND_AllocExChannel: the free or least important channel of the mask (the driver's
    // order), -1 if all outrank this note's priority.
    int Alloc(uint32_t mask, int priority, int track)
    {
        static const uint8_t order[ChannelCount] = { 4, 5, 6, 7, 2, 0, 3, 1, 8, 9, 10, 11, 14, 12, 15, 13 };
        int best = -1;
        for (int n : order)
        {
            if (!(mask & 1u << n)) continue;
            if (best < 0)
            {
                best = n;
                continue;
            }
            const Channel& c = Channels[n];
            const Channel& b = Channels[best];
            if (c.priority > b.priority) continue;
            if (c.priority != b.priority || Loudness(b) > Loudness(c)) best = n;
        }
        if (best < 0 || priority < Channels[best].priority) return -1;
        Channel& c = Channels[best];
        // (Its old track loses it and its sound stops: the driver's drop callback.)
        c.hw = false;
        c.active = false;
        // ExChannelSetup
        c.track = track;
        c.linked = ++LinkCount;
        c.length = 0;
        c.priority = (uint8_t)priority;
        c.volume = 127;
        c.start = false;
        c.autoSweep = true;
        c.midiKey = c.rootKey = 60;
        c.velocity = 127;
        c.initPan = 0;
        c.userDecay = c.userDecay2 = c.userPitch = 0;
        c.userPan = 0;
        c.panRange = 127;
        c.sweepPitch = 0;
        c.sweepLength = c.sweepCounter = 0;
        SetAttack(c, 127);
        c.envDecay = DecayCoeff(127);
        c.envSustain = 127;
        c.envRelease = DecayCoeff(127);
        c.lfo = LfoParam();
        return best;
    }

    // ExChannelVolumeCmp's measure: the volume register, less its divider.
    static int Loudness(const Channel& c)
    {
        static const int shift[4] = { 0, 1, 2, 4 };
        return ((c.volume & 0xFF) << 4) >> shift[(c.volume >> 8) & 3];
    }

    bool NoteOn(const Player& ply, Channel& c, int key, int velocity, int length, int type, const uint8_t* inst)
    {
        uint8_t release = inst[8];
        if (release == 0xFF)
        {
            length = -1;
            release = 0;
        }
        const int id = (int)(&c - Channels);
        if (type == 1)
        {
            const int slot = U16(inst + 2);
            const Wave* w = slot < 4 && ply.arcs[slot] != 0xFFFF ? Arc.GetWave(ply.arcs[slot], U16(inst)) : nullptr;
            if (!w) return false;
            c.type = 0;
            c.wave = w;
            c.waveTimer = w->timer;
        }
        else if (type == 2)
        {
            if (id < 8 || id > 13) return false;
            c.type = 1;
            c.duty = U16(inst) & 7;
            c.waveTimer = 8006;
        }
        else if (type == 3)
        {
            if (id < 14) return false;
            c.type = 2;
            c.waveTimer = 8006;
        }
        else return false;
        // ExChannelStart
        c.envAttenuation = -92544;
        c.envStatus = 0;
        c.length = length;
        c.lfoCounter = c.lfoDelayCounter = 0;
        c.start = c.active = true;
        c.midiKey = (uint8_t)key;
        c.rootKey = inst[4];
        c.velocity = (uint8_t)velocity;
        SetAttack(c, inst[5]);
        c.envDecay = DecayCoeff(inst[6]);
        c.envSustain = inst[7];
        c.envRelease = DecayCoeff(release);
        c.initPan = (int8_t)(inst[9] - 0x40);
        return true;
    }

    static int SinIdx(int x)
    {
        static const auto table = [] {
            std::array<int8_t, 33> t{};
            for (int i = 0; i <= 32; i++) t[i] = (int8_t)std::lround(127.0 * std::sin(i * 3.14159265358979 / 64));
            return t;
        }();
        if (x < 0x20) return table[x];
        if (x < 0x40) return table[0x40 - x];
        if (x < 0x60) return -table[x - 0x40];
        return -table[0x20 - (x - 0x60)];
    }

    // ExChannelLfoUpdate: the LFO's value now, then its step (SND_UpdateLfo).
    static int LfoUpdate(Channel& c)
    {
        int64_t r = 0;
        if (c.lfo.depth && c.lfoDelayCounter >= c.lfo.delay)
            r = (int64_t)SinIdx((c.lfoCounter >> 8) & 0x7F) * c.lfo.depth * c.lfo.range;
        if (r)
        {
            if (c.lfo.target == 1) r *= 60;
            else if (c.lfo.target == 0 || c.lfo.target == 2) r <<= 6;
            r >>= 14;
        }
        if (c.lfoDelayCounter < c.lfo.delay) c.lfoDelayCounter++;
        else
        {
            const uint32_t sum = c.lfoCounter + (c.lfo.speed << 6);
            uint32_t hi = sum >> 8;
            while (hi >= 0x80) hi -= 0x80;
            c.lfoCounter = (uint16_t)((sum & 0xFF) | hi << 8);
        }
        return (int)r;
    }

    static int Envelope(Channel& c)
    {
        switch (c.envStatus)
        {
        case 0:
            c.envAttenuation = -((-c.envAttenuation * c.envAttack) >> 8);
            if (c.envAttenuation == 0) c.envStatus = 1;
            break;
        case 1:
        {
            const int sustain = DecibelSquare(c.envSustain) << 7;
            c.envAttenuation -= c.envDecay;
            if (c.envAttenuation <= sustain)
            {
                c.envAttenuation = sustain;
                c.envStatus = 2;
            }
            break;
        }
        case 3: c.envAttenuation -= c.envRelease; break;
        }
        return c.envAttenuation >> 7;
    }

    static int Sweep(Channel& c)
    {
        if (c.sweepPitch == 0 || c.sweepCounter >= c.sweepLength) return 0;
        const int r = (int)((int64_t)c.sweepPitch * (c.sweepLength - c.sweepCounter) / c.sweepLength);
        if (c.autoSweep) c.sweepCounter++;
        return r;
    }

    // SND_CalcChannelVolume: 0.1 dB (-723..0) to the volume register and its divider.
    static uint16_t ChannelVolume(int v)
    {
        v = std::clamp(v, -723, 0);
        const int div = v < -240 ? 3 : v < -120 ? 2 : v < -60 ? 1 : 0;
        static const double mult[4] = { 1, 2, 4, 16 };
        const int reg = (int)std::min(127L, std::lround(127.0 * std::pow(10.0, v / 200.0) * mult[div]));
        return (uint16_t)(reg | div << 8);
    }

    // The driver's "finished" callback: the channel is free.
    static void ChannelEnd(Channel& c)
    {
        c.priority = 0;
        c.track = -1;
        c.volume = 0;
        c.active = false;
    }

    void ChannelsMain()
    {
        for (Channel& c : Channels)
        {
            if (!c.active) continue;
            if (c.start)
            {
                c.start = false;
                c.hw = true;
                c.pos = 0;
                c.noise = 0x7FFF;
                c.noiseSteps = 0;
                c.noiseOut = 0;
            }
            else if (!c.hw)
            {
                ChannelEnd(c);
                continue;
            }
            int vol = DecibelSquare(c.velocity);
            int pitch = (c.midiKey - c.rootKey) * 0x40;
            vol += Envelope(c);
            pitch += Sweep(c);
            vol += c.userDecay + c.userDecay2;
            pitch += c.userPitch;
            const int lfo = LfoUpdate(c);
            int pan = 0;
            if (c.lfo.target == 1) { if (vol > -0x8000) vol += lfo; }
            else if (c.lfo.target == 2) pan += lfo;
            else if (c.lfo.target == 0) pitch += lfo;
            pan += c.initPan;
            if (c.panRange != 127) pan = (pan * c.panRange + 0x40) >> 7;
            pan += c.userPan;
            if (c.envStatus == 3 && vol <= -723)
            {
                c.hw = false;
                ChannelEnd(c);
                continue;
            }
            c.volume = ChannelVolume(vol);
            int timer = (int)std::clamp(c.waveTimer * std::pow(2.0, -pitch / 768.0), 16.0, 65535.0);
            if (c.type == 1) timer &= 0xFFFC;
            c.timer = (uint16_t)std::max(timer, 16);
            c.pan = (uint8_t)std::clamp(pan + 0x40, 0, 127);
            // The hardware's level: the register (127 counts as 128), its divider and the pan
            // (127 as 128), as melonDS's SPU mixes a channel.
            static const double divs[4] = { 1, 0.5, 0.25, 1.0 / 16 };
            const int reg = c.volume & 0xFF;
            const double amp = (reg == 127 ? 128 : reg) / 128.0 * divs[(c.volume >> 8) & 3];
            const int hwPan = c.pan == 127 ? 128 : c.pan;
            c.gainL = (float)(amp * (128 - hwPan) / 128);
            c.gainR = (float)(amp * hwPan / 128);
        }
    }

    // m stereo samples of the playing channels added into out.
    void Mix(int16_t* out, int m)
    {
        float acc[2 * 512];
        for (int done = 0; done < m;)
        {
            const int k = std::min(m - done, 512);
            std::fill(acc, acc + 2 * k, 0.0f);
            for (Channel& c : Channels)
                if (c.hw) MixChannel(c, acc, k);
            int16_t* o = out + 2 * done;
            for (int i = 0; i < 2 * k; i++) o[i] = (int16_t)std::clamp((int)std::lround(o[i] + acc[i]), -32768, 32767);
            done += k;
        }
    }

    static void MixChannel(Channel& c, float* acc, int k)
    {
        const double step = HwClock / c.timer / OutRate;
        const float gl = c.gainL, gr = c.gainR;
        for (int i = 0; i < k; i++)
        {
            float s;
            if (c.type == 0)
            {
                const Wave& w = *c.wave;
                if (c.pos >= w.end)
                {
                    if (!w.loop)
                    {
                        c.hw = false;
                        return;
                    }
                    c.pos = w.loopStart + std::fmod(c.pos - w.loopStart, (double)(w.end - w.loopStart));
                }
                const uint32_t at = (uint32_t)c.pos;
                const float f = (float)(c.pos - at);
                s = w.data[at] + (w.data[at + 1] - w.data[at]) * f;
            }
            else if (c.type == 1)
                s = c.duty < 7 && ((int64_t)c.pos & 7) > 6 - c.duty ? 32767.0f : -32767.0f;
            else
            {
                for (const int64_t to = (int64_t)c.pos; c.noiseSteps < to; c.noiseSteps++)
                {
                    const bool bit = c.noise & 1;
                    c.noise = bit ? (c.noise >> 1) ^ 0x6000 : c.noise >> 1;
                    c.noiseOut = bit ? -0x7FFF : 0x7FFF;
                }
                s = c.noiseOut;
            }
            acc[2 * i] += s * gl;
            acc[2 * i + 1] += s * gr;
            c.pos += step;
        }
    }
};

}
