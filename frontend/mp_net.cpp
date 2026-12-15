// PokeRace: the relay link's sockets and its small JSON (see mp_net.h).
// (The sockets' headers come first, so nothing pulls in windows.h before winsock2.h.)
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

// This game's version, sent to the relay so it can tell a player whose game is older than the
// organiser's: tools/pc/build_all.sh gives the time of the newest source file (0: not known).
#ifndef SSR_BUILD
#define SSR_BUILD 0
#endif

// (The Switch's network needs libnx's own start-up, which nothing else in the program uses yet.)
#if defined(__SWITCH__)
#define MP_NO_SOCKETS
#endif

#ifndef MP_NO_SOCKETS
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET SockT;
static const SockT BadSock = INVALID_SOCKET;
static void CloseSock(SockT s) { closesocket(s); }
static bool SetBlocking(SockT s, bool on)
{
    u_long nb = on ? 0 : 1;
    return ioctlsocket(s, FIONBIO, &nb) == 0;
}
static bool TimedOut() { return WSAGetLastError() == WSAETIMEDOUT || WSAGetLastError() == WSAEWOULDBLOCK; }
static bool ConnectPending() { return WSAGetLastError() == WSAEWOULDBLOCK; }
static bool Interrupted() { return false; }
static const int SendFlags = 0;
#else
#include <cerrno>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
typedef int SockT;
static const SockT BadSock = -1;
static void CloseSock(SockT s) { close(s); }
static bool SetBlocking(SockT s, bool on)
{
    const int flags = fcntl(s, F_GETFL, 0);
    return flags >= 0 && fcntl(s, F_SETFL, on ? flags & ~O_NONBLOCK : flags | O_NONBLOCK) == 0;
}
static bool TimedOut() { return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR; }
static bool ConnectPending() { return errno == EINPROGRESS; }
static bool Interrupted() { return errno == EINTR; }
// A send to a relay that has gone would otherwise end the whole program with SIGPIPE (Linux);
// macOS has SO_NOSIGPIPE on the socket instead (see Session).
#ifdef MSG_NOSIGNAL
static const int SendFlags = MSG_NOSIGNAL;
#else
static const int SendFlags = 0;
#endif
#endif
#endif

#include "mp_net.h"

namespace
{
// The least time between two of the player's states (they go on the frames' beat, MpLink::SetState:
// this only holds back fast forward), how long a connection may take, and the waits before trying
// again (longer when the relay said no, as a full room or a name already taken will not change at once).
constexpr uint32_t MinSendGapMs = 50, ConnectTimeoutMs = 4000, RetryMs = 3000, RefusedRetryMs = 10000;
// A player standing still is said again this often, so the others (who stop drawing a player not
// heard from for 10 s, multiplayer.h) and the race page (5 s) know they are still there.
constexpr uint32_t StillThereMs = 2000;
constexpr size_t MaxLine = 4096; // (the wheel's line is the longest: its every slot's label)

std::string Upper(std::string s)
{
    for (char& c : s) c = (char)toupper((unsigned char)c);
    return s;
}

// Only what the overlay's font can show (ui.h, Canvas::Glyph), 40 characters at most by default.
std::string FontText(const std::string& s, size_t most = 40)
{
    std::string out;
    for (char c : Upper(s).substr(0, most))
        if (isalnum((unsigned char)c) || (c && strchr(" :+-./<>!()", c))) out += c;
    return out;
}

// A string for the JSON the relay reads: quotes and backslashes escaped, control characters left out.
std::string Quote(const std::string& s)
{
    std::string out = "\"";
    for (char c : s)
    {
        if (c == '"' || c == '\\') out += '\\';
        if ((unsigned char)c >= 0x20) out += c;
    }
    return out + "\"";
}
}

uint32_t MpLink::NowMs()
{
    using namespace std::chrono;
    return (uint32_t)duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

double MpLink::ClockMs()
{
    using namespace std::chrono;
    return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count();
}

void MpLink::Start(const std::string& host, int port, const std::string& room, const std::string& name,
                   const std::string& game, const std::string& password)
{
    if (Thread.joinable()) return;
    Host = host;
    Port = port;
    Room = room;
    Name = name;
    Game = game;
    Password = password;
    Quit = false;
    Thread = std::thread(&MpLink::Run, this);
}

void MpLink::Stop()
{
    Quit = true;
    if (Thread.joinable()) Thread.join();
}

void MpLink::Run()
{
#ifdef MP_NO_SOCKETS
    SetStatus("POKERACE: NO NETWORK ON THIS SYSTEM");
#else
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0)
    {
        SetStatus("POKERACE: NO NETWORK");
        return;
    }
#endif
    while (!Quit)
    {
        Refused = false;
        if (Session()) break;
        {
            // (Away from the relay, a race it may have paused no longer holds this game, unless
            // the mutator's locks are on: then it waits for the relay, the link shown lost.)
            std::lock_guard<std::mutex> lock(Mutex);
            Others.clear();
            if (!RaceState.locked || RaceState.state == "idle") RaceState = MpRace();
        }
        Id = 0;
        // (A little at a time, so that quitting the game does not wait for it.)
        const uint32_t wait = Refused ? RefusedRetryMs : RetryMs;
        for (uint32_t t = 0; t < wait && !Quit; t += 100) std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
#ifdef _WIN32
    WSACleanup();
#endif
#endif
}

bool MpLink::Session()
{
#ifdef MP_NO_SOCKETS
    return true;
#else
    SetStatus("POKERACE: CONNECTING TO " + Upper(Host));
    addrinfo hints {};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    addrinfo* found = nullptr;
    if (getaddrinfo(Host.c_str(), std::to_string(Port).c_str(), &hints, &found) != 0 || !found)
    {
        SetStatus("POKERACE: SERVER " + Upper(Host) + " NOT FOUND");
        return false;
    }
    // Connected without blocking, so that a server that never answers gives up after a few
    // seconds (and Stop is not kept waiting) instead of the system's own minute or so.
    SockT s = BadSock;
    for (addrinfo* a = found; a && s == BadSock && !Quit; a = a->ai_next)
    {
        s = socket(a->ai_family, a->ai_socktype, a->ai_protocol);
        if (s == BadSock) continue;
        bool ok = SetBlocking(s, false);
        if (ok && connect(s, a->ai_addr, (int)a->ai_addrlen) != 0)
        {
            ok = ConnectPending();
            bool ready = false;
            for (uint32_t t = 0; ok && !ready && t < ConnectTimeoutMs && !Quit; t += 100)
            {
                // (Windows tells of a refused connection only in the exception set; SO_ERROR
                // below says which it was.)
                fd_set w, e;
                FD_ZERO(&w);
                FD_ZERO(&e);
                FD_SET(s, &w);
                FD_SET(s, &e);
                timeval tv { 0, 100 * 1000 };
                const int r = select((int)s + 1, nullptr, &w, &e, &tv);
                if (r < 0 && !Interrupted()) ok = false;
                ready = r > 0;
            }
            int err = 0;
            socklen_t len = sizeof err;
            ok = ok && ready && getsockopt(s, SOL_SOCKET, SO_ERROR, (char*)&err, &len) == 0 && err == 0;
        }
        if (!ok || !SetBlocking(s, true))
        {
            CloseSock(s);
            s = BadSock;
        }
    }
    freeaddrinfo(found);
    if (s == BadSock)
    {
        if (!Quit) SetStatus("POKERACE: NO ANSWER FROM " + Upper(Host));
        return Quit;
    }
    Sock = (intptr_t)s;
    const int one = 1;
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char*)&one, sizeof one);
#ifdef SO_NOSIGPIPE
    setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, (const char*)&one, sizeof one);
#endif
    // Reads wait at most 10 ms, so the loop below also sends a state soon after its frame; a send
    // waits at most a second, so a relay that stops reading cannot hold up quitting the game.
#ifdef _WIN32
    const DWORD timeout = 10, sendTimeout = 1000;
#else
    const timeval timeout { 0, 10 * 1000 }, sendTimeout { 1, 0 };
#endif
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char*)&timeout, sizeof timeout);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char*)&sendTimeout, sizeof sendTimeout);

    auto sendAll = [&](const std::string& line) {
        size_t done = 0;
        while (done < line.size())
        {
            const int n = send(s, line.data() + done, (int)(line.size() - done), SendFlags);
            if (n <= 0) return false;
            done += (size_t)n;
        }
        return true;
    };
    bool alive = sendAll("{\"t\":\"hello\",\"v\":1,\"room\":" + Quote(Room) + ",\"name\":" + Quote(Name) +
                         ",\"game\":" + Quote(Game) + (Password.empty() ? "" : ",\"key\":" + Quote(Password)) +
                         (SSR_BUILD ? ",\"build\":" + std::to_string((long long)SSR_BUILD) : "") + "}\n");
    std::string pending;
    MpState sent;
    bool sentAny = false;
    uint32_t lastSend = 0, sentBeats = 0;
    char chunk[1024];
    while (alive && !Quit)
    {
        MpState latest, beat;
        double latestMs, beatMs;
        bool haveMine;
        uint32_t beats;
        {
            std::lock_guard<std::mutex> lock(Mutex);
            latest = Mine;
            latestMs = MineMs;
            beat = OnBeat;
            beatMs = OnBeatMs;
            beats = Beats;
            haveMine = HaveMine;
        }
        const uint32_t now = NowMs();
        // The beat's state when it changed (the others draw it on that beat: MpPeer::Heard), or
        // the latest when nothing was said for StillThereMs.
        const bool onBeat = beats != sentBeats && (!sentAny || beat != sent);
        if (Id && haveMine && (onBeat || now - lastSend >= StillThereMs) && now - lastSend >= MinSendGapMs)
        {
            const MpState& mine = onBeat ? beat : latest;
            // When it was taken, by this computer's clock (the relay takes 31 bits; the others see it go round).
            const long long takenMs = (long long)(onBeat ? beatMs : latestMs) & 0x7FFFFFFF;
            sentBeats = beats;
            char line[400];
            snprintf(line, sizeof line,
                "{\"t\":\"state\",\"map\":%d,\"x\":%d,\"y\":%d,\"z\":%d,\"fx\":%d,\"fy\":%d,\"fz\":%d,"
                "\"dir\":%d,\"gender\":%d,\"mode\":%d,\"field\":%d,\"lead\":%d,\"ms\":%lld%s%s%s%s%s%s%s%s}\n",
                mine.map, mine.x, mine.y, mine.z, (int)mine.fx, (int)mine.fy, (int)mine.fz, mine.dir, mine.gender,
                mine.mode, mine.field, mine.lead, takenMs, mine.mx >= 0 ? (",\"mx\":" + std::to_string(mine.mx)).c_str() : "",
                mine.badges >= 0 ? (",\"badges\":" + std::to_string(mine.badges)).c_str() : "",
                mine.money >= 0 ? (",\"money\":" + std::to_string(mine.money)).c_str() : "",
                mine.playtime >= 0 ? (",\"playtime\":" + std::to_string(mine.playtime)).c_str() : "",
                mine.league >= 0 ? (",\"league\":" + std::to_string(mine.league)).c_str() : "",
                mine.tp >= 0 ? (",\"tp\":" + std::to_string(mine.tp)).c_str() : "",
                mine.progress >= 0 ? (",\"progress\":" + std::to_string(mine.progress)).c_str() : "",
                mine.dex >= 0 ? (",\"dex\":" + std::to_string(mine.dex)).c_str() : "");
            alive = sendAll(line);
            sent = mine;
            sentAny = true;
            lastSend = now;
        }
        std::vector<std::string> outbox;
        if (Id)
        {
            std::lock_guard<std::mutex> lock(Mutex);
            outbox.swap(Outbox);
        }
        for (const std::string& line : outbox)
            alive = alive && sendAll(line);
        const int n = recv(s, chunk, sizeof chunk, 0);
        if (n == 0) break;
        if (n < 0)
        {
            if (TimedOut()) continue;
            break;
        }
        pending.append(chunk, (size_t)n);
        size_t nl;
        while ((nl = pending.find('\n')) != std::string::npos)
        {
            Handle(pending.substr(0, nl));
            pending.erase(0, nl + 1);
        }
        if (pending.size() > MaxLine * 4) break; // a line that never ends: not the relay
    }
    CloseSock(s);
    Sock = -1;
    {
        std::lock_guard<std::mutex> lock(Mutex);
        PingRows.clear(); // (no relay: no ping to show)
    }
    if (!Quit && !Refused) SetStatus("POKERACE: DISCONNECTED, TRYING AGAIN");
    return Quit;
#endif
}

void MpLink::Handle(const std::string& line)
{
    std::map<std::string, long long> num;
    std::map<std::string, std::string> str;
    if (line.size() > MaxLine || !ParseFlat(line, num, str)) return;
    auto get = [&](const char* k, long long lo, long long hi, int fallback) {
        auto it = num.find(k);
        if (it == num.end() || it->second < lo || it->second > hi) return fallback;
        return (int)it->second;
    };
    const std::string& t = str["t"];
    if (t == "welcome")
    {
        Id = get("id", 1, 1 << 30, 0);
        Sessions++;
        // (With the name the relay knows: a pokerace.cfg still at name=JOUEUR shows here.)
        SetStatus("POKERACE  " + Upper(str["room"]) + "  " + Name);
        std::lock_guard<std::mutex> lock(Mutex);
        RaceState.gameOver = false; // (told again after this game's first state if it still is)
    }
    else if (t == "gameover")
    {
        std::lock_guard<std::mutex> lock(Mutex);
        RaceState.gameOver = get("on", 0, 1, 0) == 1;
    }
    else if (t == "effect")
    {
        MpEffect e;
        e.id = get("id", 1, 1 << 30, 0);
        e.kind = str["kind"].substr(0, 16);
        e.amount = get("amount", -999999, 999999, 0);
        e.item = get("item", 0, 1000, 0);
        e.count = get("count", -999, 999, 0);
        e.factor = get("factor", 0, 8, 0);
        e.secs = get("secs", 0, 4 * 3600, 0); // (the night: an episode; mp_effects.h keeps the others to 10 min)
        e.keys = get("keys", 0, 0x3FF, 0);
        e.pct = get("pct", 0, 1000, 100); // ("factor" whole only: the relay says x1.3 as 130 too)
        e.type = get("type", 0, 16, 0);
        e.every = get("every", 1, 8192, 0);
        e.leaders = get("leaders", 0, 1, 0);
        e.species = get("species", 1, 1025, 0); // (national: a Black 2 hack's eggs and legends go to Pecharunt)
        e.level = get("level", 1, 100, 0);
        e.mode = str["mode"].substr(0, 8);
        e.weather = str["weather"].substr(0, 8);
        // (The rare Pokemon, between | signs; 64 at most, as the relay sends: games.MAX_RARES. An
        // owed shiny's maps the same way.)
        auto list = [](const std::string& text, int lo, int hi, std::vector<uint16_t>& out) {
            for (size_t at = 0; at < text.size() && out.size() < 64;)
            {
                size_t end = text.find('|', at);
                if (end == std::string::npos) end = text.size();
                const int v = atoi(text.c_str() + at);
                if (v >= lo && v <= hi) out.push_back((uint16_t)v);
                at = end + 1;
            }
        };
        list(str["rares"], 1, 649, e.rares);
        list(str["maps"], 0, 65535, e.maps);
        const auto pid = num.find("pid");
        if (pid != num.end() && pid->second >= 0 && pid->second <= 0xFFFFFFFFLL) e.pid = (uint32_t)pid->second;
        e.hud = FontText(str["hud"]);
        e.hint = FontText(str["hint"]);
        e.src = FontText(str["src"]);
        std::lock_guard<std::mutex> lock(Mutex);
        if (e.id && Incoming.size() < 32) Incoming.push_back(e);
    }
    else if (t == "catch")
        CatchHereFlag = get("here", 0, 1, 1) != 0;
    else if (t == "palpad")
    {
        // The others' friend codes for the Pal Pad, "NAME:KEY" between | signs (pokerace/palpad.py).
        std::lock_guard<std::mutex> lock(Mutex);
        PalPadText = str["friends"].substr(0, 1024);
        ++PalPadCount;
    }
    else if (t == "compass")
    {
        // Its lines, "name:dx:dz:most" each, between | signs (Hub._compass).
        std::vector<MpCompassRow> rows;
        const std::string& all = str["rows"];
        for (size_t at = 0; at < all.size() && rows.size() < 16;)
        {
            size_t end = all.find('|', at);
            if (end == std::string::npos) end = all.size();
            const std::string row = all.substr(at, end - at);
            at = end + 1;
            MpCompassRow r;
            char name[32];
            if (sscanf(row.c_str(), "%31[^:]:%d:%d:%d", name, &r.dx, &r.dz, &r.most) != 4) continue;
            r.name = Upper(name).substr(0, 12);
            rows.push_back(r);
        }
        std::lock_guard<std::mutex> lock(Mutex);
        CompassRows = rows;
    }
    else if (t == "now")
    {
        // Its rows, "k:WORDS" each, between | signs (pokerace/underway.py).
        std::vector<MpNowRow> rows;
        const std::string& all = str["rows"];
        for (size_t at = 0; at < all.size() && rows.size() < 12;)
        {
            size_t end = all.find('|', at);
            if (end == std::string::npos) end = all.size();
            const std::string row = all.substr(at, end - at);
            at = end + 1;
            if (row.size() < 3 || row[1] != ':' || !strchr("bmi", row[0])) continue;
            MpNowRow r { row[0], FontText(row.substr(2), 60) };
            if (!r.text.empty()) rows.push_back(r);
        }
        std::lock_guard<std::mutex> lock(Mutex);
        NowRows = rows;
    }
    else if (t == "ping") // (the relay times the way there and back: answered at once, Hub.pong)
    {
        const int n = get("n", 0, 0x7FFFFFFF, -1);
        if (n >= 0) Send("{\"t\":\"pong\",\"n\":" + std::to_string(n) + "}\n");
    }
    else if (t == "pings")
    {
        // Its rows, "id:NAME:ms" each, between | signs (Hub._pings).
        std::vector<MpPingRow> rows;
        const std::string& all = str["rows"];
        for (size_t at = 0; at < all.size() && rows.size() < 8;)
        {
            size_t end = all.find('|', at);
            if (end == std::string::npos) end = all.size();
            const std::string row = all.substr(at, end - at);
            at = end + 1;
            MpPingRow r;
            char name[32];
            if (sscanf(row.c_str(), "%d:%31[^:]:%d", &r.id, name, &r.ms) != 3 || r.ms < 0) continue;
            r.name = Upper(name).substr(0, 12);
            rows.push_back(r);
        }
        std::lock_guard<std::mutex> lock(Mutex);
        PingRows = rows;
    }
    else if (t == "wheel")
    {
        // Its slices, "bonus:share:label" each (the share in thousandths of the wheel), between | signs.
        MpWheel w;
        const std::string& all = str["slots"];
        for (size_t at = 0; at < all.size() && w.slots.size() < 64;)
        {
            size_t end = all.find('|', at);
            if (end == std::string::npos) end = all.size();
            const std::string slot = all.substr(at, end - at);
            at = end + 1;
            const size_t a = slot.find(':'), b = a == std::string::npos ? a : slot.find(':', a + 1);
            if (b == std::string::npos) return;
            MpWheel::Slot s;
            s.bonus = slot.compare(0, a, "1") == 0;
            const int share = atoi(slot.c_str() + a + 1);
            s.share = share < 1 ? 1 : share > 1000 ? 1000 : share;
            s.label = FontText(slot.substr(b + 1));
            w.slots.push_back(s);
        }
        w.result = get("i", 0, (long long)w.slots.size() - 1, -1);
        if (w.result < 0) return;
        w.secs = get("secs", 0, 60, 0);
        w.joker = get("joker", 0, 1, 0) != 0;
        std::lock_guard<std::mutex> lock(Mutex);
        w.serial = WheelState.serial + 1;
        w.heardMs = NowMs();
        WheelState = w;
    }
    else if (t == "peer")
    {
        const int id = get("id", 1, 1 << 30, 0);
        if (!id || id == Id) return;
        std::lock_guard<std::mutex> lock(Mutex);
        MpPeer& p = Others[id];
        p.id = id;
        p.colour = get("colour", 0, 3, (id - 1) & 3); // (a relay of before: by its id, as then)
        p.name = Upper(str["name"]).substr(0, 12);
        p.game = str["game"].substr(0, 4);
        MpState& st = p.state;
        st.map = get("map", 0, 65535, st.map);
        st.x = get("x", -32768, 32767, st.x);
        st.y = get("y", -32768, 32767, st.y);
        st.z = get("z", -32768, 32767, st.z);
        st.fx = get("fx", INT32_MIN, INT32_MAX, st.fx);
        st.fy = get("fy", INT32_MIN, INT32_MAX, st.fy);
        st.fz = get("fz", INT32_MIN, INT32_MAX, st.fz);
        st.dir = get("dir", 0, 3, st.dir);
        st.gender = get("gender", 0, 1, st.gender);
        st.mode = get("mode", 0, 15, st.mode);
        st.field = get("field", 0, 1, st.field);
        st.lead = get("lead", 0, (1 << 18) - 1, st.lead);
        p.hasState = p.hasState || num.count("map");
        if (num.count("fx")) p.Heard(st, ClockMs(), num.count("ms") ? get("ms", 0, 0x7FFFFFFF, 0) : -1.0);
        p.heardMs = NowMs();
    }
    else if (t == "left")
    {
        std::lock_guard<std::mutex> lock(Mutex);
        Others.erase(get("id", 1, 1 << 30, 0));
    }
    else if (t == "race")
    {
        const std::string& st = str["state"];
        if (st != "idle" && st != "running" && st != "paused" && st != "over" && st != "duel") return;
        std::string duel; // (only what the overlay's font can show)
        for (char c : Upper(str["duel"]).substr(0, 40))
            if (isalnum((unsigned char)c) || c == ' ') duel += c;
        std::vector<std::string> recap; // (its lines between | signs, in the overlay's font)
        const std::string& lines = str["recap"];
        for (size_t at = 0; at < lines.size() && recap.size() < 16;)
        {
            size_t end = lines.find('|', at);
            if (end == std::string::npos) end = lines.size();
            std::string line = FontText(lines.substr(at, end - at), 160);
            if (!line.empty()) recap.push_back(std::move(line));
            at = end + 1;
        }
        std::lock_guard<std::mutex> lock(Mutex);
        RaceState.recap = std::move(recap);
        RaceState.known = true;
        RaceState.state = st;
        RaceState.duel = duel;
        RaceState.locked = get("locked", 0, 1, 0) == 1;
        RaceState.run = get("run", 0, 0x7FFFFFFF, 0);
        RaceState.clock = get("clock", 0, 0x7FFFFFFF, 0);
        RaceState.speed = get("speed", 1, 3, 1); // (rules.SPEEDS)
        RaceState.episode = get("ep", 0, 9999, 0);
        RaceState.leftMs = get("left", 0, 180 * 60000, 0);
        RaceState.totalMs = get("total", 0, 180 * 60000, 0);
        RaceState.heardMs = NowMs();
    }
    else if (t == "music") // (the player's page: Multiplayer::SyncMusic)
    {
        std::lock_guard<std::mutex> lock(Mutex);
        MusicAsk = { get("normal", 0, 1, -1), get("off", 0, 1, -1), get("volume", 0, 100, -1) };
        MusicAsked = true;
    }
    else if (t == "outdated") // (after welcome, or when a newer game joins: shown with the status)
    {
        const std::string msg = "  " + Upper(str["msg"]).substr(0, 48);
        std::lock_guard<std::mutex> lock(Mutex);
        if (StatusText.find(msg) == std::string::npos) StatusText += msg;
    }
    else if (t == "error")
    {
        Refused = true;
        SetStatus("POKERACE: " + Upper(str["msg"]).substr(0, 40));
    }
}

bool MpLink::ParseFlat(const std::string& line, std::map<std::string, long long>& nums,
                       std::map<std::string, std::string>& strs)
{
    size_t i = 0;
    const size_t n = line.size();
    auto space = [&] {
        while (i < n && isspace((unsigned char)line[i])) i++;
    };
    auto text = [&](std::string& out) {
        if (i >= n || line[i] != '"') return false;
        i++;
        while (i < n && line[i] != '"')
        {
            char c = line[i++];
            if (c == '\\')
            {
                if (i >= n) return false;
                const char e = line[i++];
                if (e == 'u')
                {
                    // (Names are plain capitals; anything beyond ASCII is shown as ?.)
                    if (i + 4 > n) return false;
                    i += 4;
                    c = '?';
                }
                else
                    c = e == 'n' ? '\n' : e == 't' ? '\t' : e;
            }
            out += c;
        }
        if (i >= n) return false;
        i++;
        return true;
    };
    // A nested object or array, skipped: brackets counted, strings stepped over.
    auto skip = [&] {
        int depth = 0;
        do
        {
            if (i >= n) return false;
            if (line[i] == '"')
            {
                std::string ignored;
                if (!text(ignored)) return false;
                continue;
            }
            if (line[i] == '{' || line[i] == '[') depth++;
            else if (line[i] == '}' || line[i] == ']') depth--;
            i++;
        } while (depth > 0);
        return true;
    };
    space();
    if (i >= n || line[i] != '{') return false;
    i++;
    space();
    if (i < n && line[i] == '}') return true;
    while (i < n)
    {
        space();
        std::string key;
        if (!text(key)) return false;
        space();
        if (i >= n || line[i] != ':') return false;
        i++;
        space();
        if (i >= n) return false;
        const char c = line[i];
        if (c == '"')
        {
            std::string v;
            if (!text(v)) return false;
            strs[key] = v;
        }
        else if (c == '-' || isdigit((unsigned char)c))
        {
            size_t j = i + (c == '-');
            const size_t digits = j;
            while (j < n && isdigit((unsigned char)line[j])) j++;
            if (j == digits) return false;
            nums[key] = strtoll(line.substr(i, j - i).c_str(), nullptr, 10);
            i = j;
            // (A fraction or an exponent is not something the relay sends; it is stepped over.)
            while (i < n && (isdigit((unsigned char)line[i]) || strchr(".eE+-", line[i]))) i++;
        }
        else if (c == '{' || c == '[')
        {
            if (!skip()) return false;
        }
        else if (!line.compare(i, 4, "true")) { nums[key] = 1; i += 4; }
        else if (!line.compare(i, 5, "false")) { nums[key] = 0; i += 5; }
        else if (!line.compare(i, 4, "null")) i += 4;
        else
            return false;
        space();
        if (i < n && line[i] == ',')
        {
            i++;
            continue;
        }
        return i < n && line[i] == '}';
    }
    return false;
}
