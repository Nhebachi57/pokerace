// Windows' volume mixer, read for the PokeRace player's page (win_mixer.h).
#include "win_mixer.h"

#ifdef _WIN32
#include <windows.h>
#include <audioclient.h>
#include <audiopolicy.h>
#include <mmdeviceapi.h>

#include <atomic>
#include <chrono>
#include <thread>

namespace
{

// One sound session: this program's, playing now, and muted or at 0 in the mixer.
bool SessionMuted(IAudioSessionControl* s)
{
    IAudioSessionControl2* s2 = nullptr;
    ISimpleAudioVolume* vol = nullptr;
    DWORD pid = 0;
    AudioSessionState state = AudioSessionStateInactive;
    BOOL mute = FALSE;
    float level = 1;
    const bool mine = SUCCEEDED(s->QueryInterface(__uuidof(IAudioSessionControl2), (void**)&s2)) &&
                      SUCCEEDED(s2->GetProcessId(&pid)) && pid == GetCurrentProcessId() &&
                      SUCCEEDED(s2->GetState(&state)) && state == AudioSessionStateActive &&
                      SUCCEEDED(s->QueryInterface(__uuidof(ISimpleAudioVolume), (void**)&vol)) &&
                      SUCCEEDED(vol->GetMute(&mute)) && SUCCEEDED(vol->GetMasterVolume(&level));
    if (vol) vol->Release();
    if (s2) s2->Release();
    return mine && (mute || level < 0.01f);
}

// One output (speakers, headphones...): one of this program's sessions on it muted.
bool DeviceMuted(IMMDevice* dev)
{
    IAudioSessionManager2* mgr = nullptr;
    IAudioSessionEnumerator* list = nullptr;
    int count = 0;
    bool muted = false;
    if (SUCCEEDED(dev->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr, (void**)&mgr)) &&
        SUCCEEDED(mgr->GetSessionEnumerator(&list)) && SUCCEEDED(list->GetCount(&count)))
        for (int i = 0; i < count && !muted; i++)
        {
            IAudioSessionControl* s = nullptr;
            if (FAILED(list->GetSession(i, &s))) continue;
            muted = SessionMuted(s);
            s->Release();
        }
    if (list) list->Release();
    if (mgr) mgr->Release();
    return muted;
}

// On any output now (the program plays on Windows' default one, which the player may change).
bool Muted()
{
    IMMDeviceEnumerator* en = nullptr;
    IMMDeviceCollection* devs = nullptr;
    UINT n = 0;
    bool muted = false;
    if (SUCCEEDED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&en)) &&
        SUCCEEDED(en->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &devs)) && SUCCEEDED(devs->GetCount(&n)))
        for (UINT d = 0; d < n && !muted; d++)
        {
            IMMDevice* dev = nullptr;
            if (FAILED(devs->Item(d, &dev))) continue;
            muted = DeviceMuted(dev);
            dev->Release();
        }
    if (devs) devs->Release();
    if (en) en->Release();
    return muted;
}

}

// On a thread of its own: asking Windows can take a few milliseconds, not to be taken from a frame.
bool WinMixer::MutedNow()
{
    static std::atomic<bool> muted{ false };
    static const bool started = (std::thread([] {
                                     CoInitializeEx(nullptr, COINIT_MULTITHREADED);
                                     for (;;)
                                     {
                                         muted = Muted();
                                         std::this_thread::sleep_for(std::chrono::seconds(2));
                                     }
                                 }).detach(),
                                 true);
    (void)started;
    return muted;
}

#else

bool WinMixer::MutedNow() { return false; }

#endif
