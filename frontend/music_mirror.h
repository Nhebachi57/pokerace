#pragma once
// The games' music at normal speed while they run faster (fast forward, a race's speed rules).
// The game's own sound driver keeps playing everything, sped up, but the channels its music
// players use are left out of the mix (melonDS's SPU, SsrAudio.h), and a copy of the driver
// (music_synth.h) plays the same songs at the real clock's pace instead. Each frame the copy
// follows what the game does with its players: which song (found in the ROM's sound archive
// from the data the driver reads), stopped, paused, faded, tempo. Sound effects, cries and
// fanfares stay the game's own.
//
// The driver's work area (SNDi_Work: 16 channels, 16 players, 32 tracks; layouts from the
// decompiled driver, pret/pokediamond) is found in the ARM7's memory by the numbers its channels
// and players carry. Once a song is copied it plays on at normal speed until the game changes
// it, so the music does not jump when fast forward stops.

#include "NDS.h"
#include "SsrAudio.h"
#include "music_synth.h"

#include <cstdio>
#include <memory>

namespace Music
{

class Mirror
{
public:
    // After each DS frame: enabled (FAST FORWARD MUSIC), fast (the game runs faster than normal
    // now), gain (the music's volume, the game's own and the copy's: 256 as it is, 0 off).
    void Frame(melonDS::NDS& nds, bool enabled, bool fast, int gain)
    {
        Nds = &nds;
        Gain = std::clamp(gain, 0, 256);
        SsrAudio::MusicGain = Gain;
        if (!enabled && AnyOn()) StopAll();
        // (Followed even with nothing to copy or to turn down: the player's page shows the song, Now.)
        if (!LoadArchive() || !FindWork()) return;
        if (!SsrAudio::OnChannelStart)
            SsrAudio::OnChannelStart = [this](const void* console, uint32_t ch) {
                if (console == Nds) ChannelStart(ch);
            };
        bool changed = false;
        for (int p = 0; p < PlayerCount; p++) changed |= FollowPlayer(p, enabled && fast);
        if (changed || !Known) UpdateMuteMask(); // (and the songs already playing when it starts looking)
        Known = true;
    }

    // Copied music is playing (or its last notes fading).
    bool Playing() const { return Synth_ && Synth_->AnyActive(); }

    // The music the game plays now, for the player's page (multiplayer.h, SyncMusic): its name in
    // the sound archive, nullptr when none, and whether the game paused it (for a fanfare, say).
    // The song started last wins, a playing one over a paused one; silent placeholders are none.
    const char* Now(bool& paused) const
    {
        int best = -1;
        for (int p = 0; p < PlayerCount; p++)
        {
            const PlayerState& st = State[p];
            if (!st.base || st.seq < 0) continue;
            const std::string& n = Arc.Seqs[st.seq].name;
            if (n.find("DUMMY") != n.npos || n.find("DMY") != n.npos || n.find("SILENCE") != n.npos) continue;
            if (best < 0 || st.paused < State[best].paused || (st.paused == State[best].paused && st.since > State[best].since))
                best = p;
        }
        paused = best >= 0 && State[best].paused;
        return best >= 0 ? Name(State[best].seq) : nullptr;
    }

    // The copied music for n stereo samples, added into out at the music's volume.
    void Render(int16_t* out, int n)
    {
        if (!Synth_) return;
        if (Gain == 256)
        {
            Synth_->Render(out, n);
            return;
        }
        Scratch.assign((size_t)n * 2, 0);
        Synth_->Render(Scratch.data(), n); // (silent or not, the copy keeps its pace)
        for (int i = 0; i < n * 2; i++) out[i] = (int16_t)std::clamp(out[i] + (Scratch[i] * Gain >> 8), -32768, 32767);
    }

private:
    static constexpr uint32_t ChanSize = 0x54, PlayersAt = 0x540, PlayerSize = 0x24, TracksAt = 0x780,
                              TrackSize = 0x40, TrackCount = 32, WorkSize = 0x1180;

    struct PlayerState
    {
        bool on = false; // the copy plays this player's song
        uint32_t base = 0, bank = 0; // the game's song (its data and bank in memory), 0: none
        int seq = -1; // its sequence in the archive if it is music
        bool paused = false; // the game paused it
        uint32_t since = 0; // when it started, as Started counts (Now)
        bool muted[TracksPerPlayer] = {};
    };

    melonDS::NDS* Nds = nullptr;
    const uint8_t* Rom = nullptr;
    uint32_t RomSize = 0;
    Sdat Arc;
    std::unique_ptr<Synth> Synth_;
    uint32_t Work = 0; // SNDi_Work's ARM7 address, 0: not found yet
    int ScanWait = 0;
    bool Known = false; // the players' songs have been seen at least once
    int Gain = 256;
    uint32_t Started = 0; // songs seen starting
    std::vector<int16_t> Scratch;
    PlayerState State[PlayerCount];

    // ---- The ARM7's memory: main RAM, the shared WRAM it has, its own WRAM.

    const uint8_t* At(uint32_t a, uint32_t size, uint32_t* regionMask = nullptr) const
    {
        const melonDS::NDS& n = *Nds;
        const uint8_t* mem = nullptr;
        uint32_t mask = 0;
        if (a >> 24 == 0x02) mem = n.MainRAM, mask = n.MainRAMMask;
        else if (a >= 0x03800000 && a < 0x04000000) mem = n.ARM7WRAM, mask = n.ARM7WRAMSize - 1;
        else if (a >> 24 == 0x03)
        {
            if (n.SWRAM_ARM7.Mem) mem = n.SWRAM_ARM7.Mem, mask = n.SWRAM_ARM7.Mask;
            else mem = n.ARM7WRAM, mask = n.ARM7WRAMSize - 1;
        }
        if (!mem || (a & mask) + size > mask + 1) return nullptr;
        if (regionMask) *regionMask = mask;
        return mem + (a & mask);
    }
    uint8_t R8(uint32_t a) const
    {
        const uint8_t* p = At(a, 1);
        return p ? *p : 0;
    }
    uint16_t R16(uint32_t a) const
    {
        const uint8_t* p = At(a, 2);
        return p ? U16(p) : 0;
    }
    uint32_t R32(uint32_t a) const
    {
        const uint8_t* p = At(a, 4);
        return p ? U32(p) : 0;
    }
    // A pointer into the game's memory and the bytes readable from it.
    const uint8_t* Span(uint32_t a, uint32_t& avail) const
    {
        avail = 0;
        uint32_t mask = 0;
        const uint8_t* p = At(a, 1, &mask);
        if (!p) return nullptr;
        avail = mask + 1 - (a & mask);
        return p;
    }

    uint32_t PlayerAt(int p) const { return Work + PlayersAt + PlayerSize * p; }
    uint32_t TrackAt(int idx) const { return Work + TracksAt + TrackSize * idx; }

    // ---- Finding things.

    bool LoadArchive()
    {
        const auto* cart = Nds->GetNDSCart();
        const uint8_t* rom = cart ? cart->GetROM() : nullptr;
        const uint32_t size = cart ? cart->GetROMLength() : 0;
        if (rom == Rom && size == RomSize) return Synth_ != nullptr;
        Rom = rom;
        RomSize = size;
        Synth_.reset();
        Work = 0;
        Known = false;
        for (PlayerState& st : State) st = PlayerState();
        SsrAudio::MuteMask = SsrAudio::MusicMask = 0;
        if (rom && Arc.Load(rom, size))
        {
            Synth_ = std::make_unique<Synth>(Arc);
            int music = 0;
            for (const SeqInfo& s : Arc.Seqs) music += s.music;
            fprintf(stderr, "[music] sound archive: %d sequences, %d of them music\n", (int)Arc.Seqs.size(), music);
        }
        else fprintf(stderr, "[music] no sound archive in the ROM: the music follows the game's speed\n");
        return Synth_ != nullptr;
    }

    bool LooksLikeWork(const uint8_t* p) const
    {
        for (int i = 0; i < ChannelCount; i++)
            if (p[ChanSize * i] != i) return false;
        for (int i = 0; i < PlayerCount; i++)
            if (p[PlayersAt + PlayerSize * i + 1] != i) return false;
        return true;
    }

    // SNDi_Work, checked each frame, looked for again (every 2 seconds) when it is not there.
    bool FindWork()
    {
        if (Work)
        {
            if (R8(Work + ChanSize * 15) == 15 && R8(PlayerAt(15) + 1) == 15 && R8(Work + ChanSize) == 1) return true;
            fprintf(stderr, "[music] lost the sound driver at 0x%08X\n", Work);
            StopAll();
            Work = 0;
        }
        if (ScanWait > 0)
        {
            ScanWait--;
            return false;
        }
        ScanWait = 120;
        // The ARM7's WRAM with the shared WRAM before it (one block for the ARM7), then main RAM.
        std::vector<uint8_t> wram;
        const uint32_t from = 0x037F8000, to = 0x03810000;
        for (uint32_t a = from; a < to; a++) wram.push_back(R8(a));
        for (uint32_t o = 0; !Work && o + WorkSize <= wram.size(); o += 4)
            if (LooksLikeWork(&wram[o])) Work = from + o;
        const uint32_t ram = Nds->MainRAMMask + 1;
        for (uint32_t o = 0; !Work && o + WorkSize <= ram; o += 4)
            if (LooksLikeWork(Nds->MainRAM + o)) Work = 0x02000000 + o;
        if (Work) fprintf(stderr, "[music] sound driver found at 0x%08X\n", Work);
        return Work != 0;
    }

    // The player whose track owns channel ch (the driver's callback data: its track), -1 if none.
    int Owner(int ch) const
    {
        const uint32_t ud = R32(Work + ChanSize * ch + 0x4C), tracks = Work + TracksAt;
        if (ud < tracks || ud >= tracks + TrackCount * TrackSize || (ud - tracks) % TrackSize) return -1;
        const uint32_t idx = (ud - tracks) / TrackSize;
        for (int p = 0; p < PlayerCount; p++)
            for (int s = 0; s < TracksPerPlayer; s++)
                if (R8(PlayerAt(p) + 8 + s) == idx) return p;
        return -1;
    }

    // ---- Following the game.

    bool AnyOn() const
    {
        for (const PlayerState& st : State)
            if (st.on) return true;
        return false;
    }

    const char* Name(int seq) const { return seq >= 0 && seq < (int)Arc.Seqs.size() ? Arc.Seqs[seq].name.c_str() : "?"; }

    void StopAll()
    {
        for (int p = 0; p < PlayerCount; p++)
            if (State[p].on)
            {
                Synth_->Stop(p);
                State[p].on = false;
            }
        SsrAudio::MuteMask = 0;
    }

    // One of the game's players: the copy started, stopped or kept in step. True if it started
    // or stopped, or the game changed the song (music or not: the channels to turn down).
    bool FollowPlayer(int p, bool fast)
    {
        PlayerState& st = State[p];
        const uint32_t pa = PlayerAt(p);
        const uint8_t flags = R8(pa);
        uint32_t base = 0, bank = 0;
        const uint8_t t0 = R8(pa + 8);
        if ((flags & 3) == 3 && t0 < TrackCount) // active and prepared
        {
            base = R32(TrackAt(t0) + 0x24);
            bank = R32(pa + 0x20);
        }
        const bool changedSong = base != st.base || bank != st.bank;
        const bool appeared = Known && changedSong;
        if (changedSong)
        {
            st.base = base;
            st.bank = bank;
            uint32_t avail = 0, bankAvail = 0;
            const uint8_t* s = base ? Span(base, avail) : nullptr;
            const uint8_t* b = bank ? Span(bank, bankAvail) : nullptr;
            st.seq = s ? Arc.FindMusic(s, avail, b, bankAvail) : -1;
            st.since = ++Started;
            if (st.seq >= 0) fprintf(stderr, "[music] player %d: %s at 0x%08X, bank 0x%08X\n", p, Name(st.seq), base, bank);
        }
        st.paused = flags & 4;
        bool changed = changedSong;
        if (st.on && (changedSong || !base))
        {
            fprintf(stderr, "[music] player %d: %s stopped\n", p, Name(Synth_->Players[p].seq));
            Synth_->Stop(p);
            st.on = false;
            changed = true;
        }
        if (!st.on && fast && base && st.seq >= 0)
        {
            if (!Synth_->Load(p, st.seq))
            {
                fprintf(stderr, "[music] player %d: %s has no data or bank in the archive\n", p, Name(st.seq));
                st.seq = -1;
                return changed;
            }
            // A song that has just started plays from its start; one already playing (fast
            // forward pressed in the middle of it) from where the game is in it.
            if (appeared) Synth_->Start(p);
            else Attach(p, base);
            for (int s = 0; s < TracksPerPlayer; s++)
            {
                const uint8_t idx = R8(pa + 8 + s);
                st.muted[s] = idx < TrackCount && (R8(TrackAt(idx)) & 4);
            }
            fprintf(stderr, "[music] player %d: %s %s\n", p, Name(st.seq), appeared ? "started" : "joined");
            st.on = changed = true;
        }
        if (st.on) Follow(p, flags);
        return changed;
    }

    // The game's state of a player and its tracks copied in, as the driver keeps them.
    // shortcut: the sequences' variables start at -1 (the game's are in its shared work area,
    // not looked for); copy them too if a song turns out to branch on one.
    void Attach(int p, uint32_t base)
    {
        Player& ply = Synth_->Players[p];
        const uint32_t pa = PlayerAt(p);
        ply.volume = R8(pa + 5);
        ply.tempo = R16(pa + 0x18);
        ply.tempoRatio = R16(pa + 0x1A);
        ply.tempoCounter = R16(pa + 0x1C);
        for (int s = 0; s < TracksPerPlayer; s++)
        {
            const uint8_t idx = R8(pa + 8 + s);
            if (idx >= TrackCount) continue;
            const uint32_t ta = TrackAt(idx);
            Track& t = ply.tracks[s];
            const uint8_t f = R8(ta);
            t.has = true;
            t.noteWait = f & 2;
            t.muted = f & 4;
            t.tie = f & 8;
            t.portamento = f & 0x20;
            t.cmp = f & 0x40;
            t.channelMaskOn = f & 0x80;
            t.panRange = R8(ta + 1);
            t.program = R16(ta + 2);
            t.volume = R8(ta + 4);
            t.expression = R8(ta + 5);
            t.pitchBend = (int8_t)R8(ta + 6);
            t.bendRange = R8(ta + 7);
            t.pan = (int8_t)R8(ta + 8);
            t.extPan = (int8_t)R8(ta + 9);
            t.extFader = (int16_t)R16(ta + 0xA);
            t.extPitch = (int16_t)R16(ta + 0xC);
            t.envAttack = R8(ta + 0xE);
            t.envDecay = R8(ta + 0xF);
            t.envSustain = R8(ta + 0x10);
            t.envRelease = R8(ta + 0x11);
            t.priority = R8(ta + 0x12);
            t.transpose = (int8_t)R8(ta + 0x13);
            t.portamentoKey = R8(ta + 0x14);
            t.portamentoTime = R8(ta + 0x15);
            t.sweepPitch = (int16_t)R16(ta + 0x16);
            t.mod = { R8(ta + 0x18), R8(ta + 0x19), R8(ta + 0x1A), R8(ta + 0x1B), R16(ta + 0x1C) };
            t.channelMask = R16(ta + 0x1E);
            t.wait = (int32_t)R32(ta + 0x20);
            const uint32_t cur = R32(ta + 0x28);
            t.started = cur != 0;
            t.cur = cur - base;
            t.callDepth = std::min<uint8_t>(R8(ta + 0x3B), CallDepth);
            for (int i = 0; i < CallDepth; i++)
            {
                t.callStack[i] = R32(ta + 0x2C + 4 * i) - base;
                t.loopCount[i] = R8(ta + 0x38 + i);
            }
        }
        ply.active = ply.prepared = true;
    }

    // What the game sets on a playing song: pause, volumes (fades), pans, pitches, tempo,
    // priority, muted tracks.
    void Follow(int p, uint8_t flags)
    {
        Player& ply = Synth_->Players[p];
        if (!ply.active) return;
        const uint32_t pa = PlayerAt(p);
        Synth_->Pause(p, flags & 4);
        ply.prio = R8(pa + 4);
        ply.extFader = (int16_t)R16(pa + 6);
        ply.tempoRatio = R16(pa + 0x1A);
        for (int s = 0; s < TracksPerPlayer; s++)
        {
            const uint8_t idx = R8(pa + 8 + s);
            Track& t = ply.tracks[s];
            if (idx >= TrackCount || !t.has) continue;
            const uint32_t ta = TrackAt(idx);
            t.extPan = (int8_t)R8(ta + 9);
            t.extFader = (int16_t)R16(ta + 0xA);
            t.extPitch = (int16_t)R16(ta + 0xC);
            // (Only when the game changes it: the song's own mute commands run in the copy too.)
            const bool muted = R8(ta) & 4;
            if (muted != State[p].muted[s])
            {
                State[p].muted[s] = muted;
                Synth_->Mute(p, s, muted);
            }
        }
    }

    // ---- Muting the game's music channels, or turning them down.

    static void SetBit(uint16_t& mask, uint32_t ch, bool on) { mask = on ? mask | 1 << ch : mask & ~(1 << ch); }

    // A channel the game starts: silent if it plays a note of a copied song, at the music's
    // volume if of a music song.
    void ChannelStart(uint32_t ch)
    {
        if (!Work || ch >= ChannelCount) return;
        const int p = AnyOn() || Gain != 256 ? Owner(ch) : -1;
        SetBit(SsrAudio::MuteMask, ch, p >= 0 && State[p].on);
        SetBit(SsrAudio::MusicMask, ch, p >= 0 && State[p].seq >= 0);
    }

    // When copies start or stop, or songs change: the channels playing their notes now. (The
    // others keep what they had: a stopped song's last notes fade out unheard, a new one's start heard.)
    void UpdateMuteMask()
    {
        for (int ch = 0; ch < ChannelCount; ch++)
        {
            const int p = Owner(ch);
            if (p < 0) continue;
            SetBit(SsrAudio::MuteMask, ch, State[p].on);
            SetBit(SsrAudio::MusicMask, ch, State[p].seq >= 0);
        }
    }
};

}
