// Compile the product adapter into a standalone test. No HDF service is registered.
// Only the interface types are stand-ins. Open, upload, play, stop and state are real.
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
#include <time.h>
#include <unistd.h>

enum { HDF_SUCCESS = 0, HDF_FAILURE = -1, HDF_ERR_INVALID_PARAM = -2, HDF_ERR_NOT_SUPPORT = -3 };
struct HdfVibratorInfoVdi { int deviceId, vibratorId, isLocal; };
struct HapticCapacityVdi { int vibratorId; };
struct HdfEffectInfoVdi { int duration; bool isSupportEffect; };
struct HdfCompositeEffectVdi {};
struct HapticPaketVdi {};
using HdfVibratorModeVdi = int;
struct IVibratorInterfaceVdi {};
#include "standalone.inc"
using OHOS::HDI::Vibrator::V1_1::VibratorInterfaceImpl;

static int64_t Now()
{
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

static bool Idle(VibratorInterfaceImpl &adapter)
{
    bool active = true;
    return adapter.IsVibratorRunning(active) == HDF_SUCCESS && !active;
}

static bool Check(VibratorInterfaceImpl &adapter, const char *name, int duration, int strength, bool cancel)
{
    std::string id = std::string("haptic.effect.") + name;
    HdfEffectInfoVdi info = {};
    if (adapter.GetEffectInfo(id, info) || !info.isSupportEffect || info.duration != duration || !Idle(adapter))
        return false;
    int64_t start = Now(), on = -1, off = -1, stopped = -1;
    int rc = strength == 100 ? adapter.Start(id) : adapter.StartByIntensity(id, strength);
    if (rc) return false;
    while (Now() - start < 300) {
        bool active;
        if (adapter.IsVibratorRunning(active) != HDF_SUCCESS) return false;
        int64_t elapsed = Now() - start;
        if (active && on < 0) on = elapsed;
        if (active && cancel && elapsed - on >= 15 && stopped < 0) {
            if (adapter.Stop(0)) return false;
            stopped = elapsed;
        }
        if (!active && on >= 0) {
            off = elapsed;
            break;
        }
        usleep(1000);
    }
    printf("%s percent=%d duration=%d on=%lld off=%lld stop=%lld span=%lld\n",
        name, strength, duration, (long long)on, (long long)off, (long long)stopped, (long long)(off-on));
    if (on < 0 || off <= on) return false;
    if (cancel) return stopped > on && off - on < duration - 10;
    return off - on >= duration - 12 && off - on <= duration + 30;
}

int main()
{
    setbuf(stdout, nullptr);
    alarm(10);
    VibratorInterfaceImpl adapter;
    if (!Idle(adapter) || adapter.Init()) return 1;
    HdfEffectInfoVdi info = {100, true};
    if (adapter.GetEffectInfo("haptic.effect.unknown", info) || info.isSupportEffect || info.duration ||
        adapter.Start("haptic.effect.unknown") != HDF_ERR_NOT_SUPPORT ||
        adapter.StartByIntensity("haptic.effect.hard", 0) != HDF_ERR_INVALID_PARAM ||
        adapter.StartByIntensity("haptic.effect.hard", 101) != HDF_ERR_INVALID_PARAM ||
        !Idle(adapter)) return 2;
    for (int intensity : {100, 50}) {
        if (!Check(adapter, "soft", 48, intensity, false)) return 3;
        usleep(250000);
        if (!Check(adapter, "hard", 72, intensity, false)) return 4;
        usleep(250000);
        if (!Check(adapter, "sharp", 24, intensity, false)) return 5;
        usleep(250000);
    }
    if (!Check(adapter, "hard", 72, 100, true)) return 6;
    usleep(100000);
    if (!Idle(adapter) || adapter.Stop(0)) return 7;
    puts("PASS");
}
