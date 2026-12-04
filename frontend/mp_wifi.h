// PokeRace: the DS's own Wi-Fi, so the games' Nintendo WFC features (Platinum's Wi-Fi Club, where
// two players battle) reach a revival service on the internet.
//
// melonDS's user-mode network (Net_Slirp, libslirp: no administrator rights, no extra driver)
// carries the DS's packets. The console keeps a firmware of its own, firmware.bin beside the
// saves, so its MAC address and the Nintendo WFC settings the game writes there (the friend code
// depends on them) stay the same from one session to the next, and differ from the other players'
// (melonDS's generated firmware gives every console 00:09:BF:11:22:33, which the service would
// take for one console). Connection 1's DNS is set to the service's: Kaeru WFC (178.62.43.212),
// which hands the games on to Wiimmfi. An unmodified ROM connects as it is: the services get past
// the DS's certificate check themselves (KaeruTeam/nds-constraint).
//
// pokerace.cfg (see multiplayer.h):  wifi=on|off (on when the file is there), wfc_dns=<IPv4>
// Only PC builds have the network (SSR_WIFI); elsewhere the DS's Wi-Fi finds nothing, as before.
#pragma once
#include <string>

namespace melonDS
{
class Firmware;
}

namespace MpWifi
{
// configPath: the settings file (pokerace.cfg is looked for beside it); saveDir: where the
// console's firmware is kept.
void Setup(const std::string& configPath, const std::string& saveDir);
bool On();
// The console's firmware (only when On): the one kept, or a new one with a MAC address of its own,
// and connection 1's DNS set to the service's either way.
melonDS::Firmware MakeFirmware();
// The network, once the console is made (only when On).
void Start();
// The game wrote to the firmware (its Nintendo WFC settings): kept for the next session.
void SaveFirmware(const melonDS::Firmware& fw);
// A file kept beside the console's firmware (only when On, else ""): what goes with this console,
// as a game's Wi-Fi profile (mp_palpad.h).
std::string Beside(const std::string& name);
}
