// PokeRace: the DS's Wi-Fi (see mp_wifi.h), and melonDS's Platform::Net_* for it.
// (Winsock first, so nothing pulls in windows.h before winsock2.h.)
#if defined(SSR_WIFI) && defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <winsock2.h>
#endif

#include "mp_wifi.h"

#include <cctype>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <memory>
#include <random>
#include <string>
#include <vector>

#include "Platform.h"
#include "SPI_Firmware.h"
#ifdef SSR_WIFI
#include "Net.h"
#include "Net_Slirp.h"
#endif

namespace
{
// Kaeru WFC's DNS: it sends the Nintendo WFC names to Wiimmfi (and its own SSL front), and
// Wiimmfi has Gen 4's Pokemon in full ("pokemondpds"). Its Wii DNS (95.217.77.181) does not
// answer for the DS's Pokemon, and AltWFC is a separate world the others would not be in.
const char* const DefaultDns = "178.62.43.212";

bool WifiOn = false;
std::string FirmwarePath;
melonDS::IpAddress Dns {};

std::string Trim(const std::string& s)
{
    size_t a = 0, b = s.size();
    while (a < b && isspace((unsigned char)s[a])) a++;
    while (b > a && isspace((unsigned char)s[b - 1])) b--;
    return s.substr(a, b - a);
}

bool ParseIp(const std::string& s, melonDS::IpAddress& ip)
{
    unsigned a, b, c, d;
    char extra;
    if (sscanf(s.c_str(), "%u.%u.%u.%u%c", &a, &b, &c, &d, &extra) != 4 || a > 255 || b > 255 || c > 255 || d > 255)
        return false;
    ip = { (melonDS::u8)a, (melonDS::u8)b, (melonDS::u8)c, (melonDS::u8)d };
    return true;
}

std::vector<uint8_t> ReadAll(const std::string& path)
{
    std::vector<uint8_t> data;
    FILE* f = fopen(path.c_str(), "rb");
    if (!f) return data;
    if (fseek(f, 0, SEEK_END) == 0)
    {
        const long n = ftell(f);
        if (n > 0 && n <= 0x80000 && fseek(f, 0, SEEK_SET) == 0)
        {
            data.resize((size_t)n);
            if (fread(data.data(), 1, data.size(), f) != data.size()) data.clear();
        }
    }
    fclose(f);
    return data;
}

#ifdef SSR_WIFI
melonDS::Net Network;
bool Started = false;
#endif
}

void MpWifi::Setup(const std::string& configPath, const std::string& saveDir)
{
    const size_t slash = configPath.find_last_of("/\\");
    const std::string cfg = (slash == std::string::npos ? std::string(".") : configPath.substr(0, slash)) + "/pokerace.cfg";
    std::ifstream f(cfg);
    if (!f) return; // (no PokeRace: the console as it always was)
    std::string wifi = "on", dns = DefaultDns, line;
    while (std::getline(f, line))
    {
        line = Trim(line);
        const size_t eq = line.find('=');
        if (line.empty() || line[0] == '#' || eq == std::string::npos) continue;
        const std::string k = Trim(line.substr(0, eq)), v = Trim(line.substr(eq + 1));
        if (k == "wifi") wifi = v;
        else if (k == "wfc_dns") dns = v;
    }
    if (wifi == "off") return;
#ifndef SSR_WIFI
    fprintf(stderr, "[wifi] the DS's Wi-Fi is not in this build\n");
#else
    if (!ParseIp(dns, Dns))
    {
        fprintf(stderr, "[wifi] %s: wfc_dns=%s is not an IPv4 address; Wi-Fi off\n", cfg.c_str(), dns.c_str());
        return;
    }
    FirmwarePath = saveDir + "/firmware.bin";
    WifiOn = true;
    fprintf(stderr, "[wifi] on: Nintendo WFC through the DNS %s, the console's firmware in %s\n", dns.c_str(),
        FirmwarePath.c_str());
#endif
}

bool MpWifi::On() { return WifiOn; }

std::string MpWifi::Beside(const std::string& name)
{
    if (!WifiOn) return std::string();
    const size_t slash = FirmwarePath.find_last_of("/\\");
    return (slash == std::string::npos ? std::string(".") : FirmwarePath.substr(0, slash)) + "/" + name;
}

melonDS::Firmware MpWifi::MakeFirmware()
{
    // (The new one is there alone when the program stopped between the two steps of SaveFirmware.)
    std::vector<uint8_t> data = ReadAll(FirmwarePath);
    if (data.empty()) data = ReadAll(FirmwarePath + ".new");
    const bool kept = data.size() == melonDS::DEFAULT_FIRMWARE_LENGTH;
    melonDS::Firmware fw = kept ? melonDS::Firmware(data.data(), (melonDS::u32)data.size()) : melonDS::Firmware(0);
    if (!kept)
    {
        // A MAC address of its own: Nintendo's prefix, the rest at random.
        std::random_device rd;
        melonDS::MacAddress& mac = fw.GetHeader().MacAddr;
        mac = { 0x00, 0x09, 0xBF, (melonDS::u8)rd(), (melonDS::u8)rd(), (melonDS::u8)rd() };
    }
    melonDS::Firmware::WifiAccessPoint& ap = fw.GetAccessPoints()[0];
    ap.PrimaryDns = Dns;
    ap.SecondaryDns = Dns;
    fw.UpdateChecksums();
    const melonDS::MacAddress& mac = fw.GetHeader().MacAddr;
    fprintf(stderr, "[wifi] %s firmware, MAC %02X:%02X:%02X:%02X:%02X:%02X\n", kept ? "the console's" : "a new", mac[0],
        mac[1], mac[2], mac[3], mac[4], mac[5]);
    if (!kept) SaveFirmware(fw);
    return fw;
}

void MpWifi::SaveFirmware(const melonDS::Firmware& fw)
{
    if (!WifiOn) return;
    // Written beside it, then put in its place, so a crash never leaves half a firmware.
    const std::string tmp = FirmwarePath + ".new";
    FILE* f = fopen(tmp.c_str(), "wb");
    if (!f)
    {
        fprintf(stderr, "[wifi] cannot write %s\n", tmp.c_str());
        return;
    }
    const bool written = fwrite(fw.Buffer(), 1, fw.Length(), f) == fw.Length();
    if (fclose(f) != 0 || !written)
    {
        fprintf(stderr, "[wifi] cannot write %s\n", tmp.c_str());
        std::remove(tmp.c_str());
        return;
    }
    // (rename does not replace a file on Windows.)
    std::remove(FirmwarePath.c_str());
    if (std::rename(tmp.c_str(), FirmwarePath.c_str()) != 0) fprintf(stderr, "[wifi] cannot replace %s\n", FirmwarePath.c_str());
}

void MpWifi::Start()
{
#ifdef SSR_WIFI
    if (!WifiOn || Started) return;
#ifdef _WIN32
    // (libslirp's sockets need Winsock; it stays up until the program ends.)
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0)
    {
        fprintf(stderr, "[wifi] no network (Winsock)\n");
        return;
    }
#endif
    Network.SetDriver(std::make_unique<melonDS::Net_Slirp>([](const melonDS::u8* data, int len) { Network.RXEnqueue(data, len); }));
    Network.RegisterInstance(0);
    Started = true;
#endif
}

namespace melonDS::Platform
{

int Net_SendPacket(u8* data, int len, void*)
{
#ifdef SSR_WIFI
    if (Started) Network.SendPacket(data, len, 0);
#else
    (void)data;
    (void)len;
#endif
    return 0;
}

int Net_RecvPacket(u8* data, void*)
{
#ifdef SSR_WIFI
    return Started ? Network.RecvPacket(data, 0) : 0;
#else
    (void)data;
    return 0;
#endif
}

}
