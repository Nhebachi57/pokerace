// ssrecomp: the sound channels' mix, changed from the frontend: channels left out of it (they
// still run, unheard, and are left out of the sound capture too) and a hook told of each
// channel's start, which may change them. frontend/music_mirror.h plays the games' music itself
// while they run faster. Not in save states: the frontend sets them again.
// (Not in the SPU class on purpose: the recompiled code includes NDS.h, so a change there would
// rebuild all of it.)
#pragma once
#include <cstdint>
#include <functional>

namespace SsrAudio
{
inline uint16_t MuteMask = 0;
// The channels playing the game's music, mixed at MusicGain (256: as the game has them).
inline uint16_t MusicMask = 0;
inline int MusicGain = 256;
// The console (its NDS object) and the channel.
inline std::function<void(const void* nds, uint32_t channel)> OnChannelStart;
}
