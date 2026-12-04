#pragma once
// Whether Windows' volume mixer has this program muted (or at no volume), for the PokeRace player's
// page (multiplayer.h, SyncMusic), which would otherwise say a song plays while nothing is heard.
// Read only: the player turns it back on themselves, the program never changes it. In
// win_mixer.cpp, because Windows' sound headers bring windows.h, which main.cpp keeps away.

namespace WinMixer
{
// As last seen, looked at every 2 seconds from the first call on; always false off Windows.
bool MutedNow();
}
