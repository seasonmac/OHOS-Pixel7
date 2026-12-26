#pragma once
#include <cstdint>
#include <cstring>

namespace panther::spot {
// P10 effective_state in panel-samsung-drv.h, not a boolean.
enum Mode : uint32_t { Off = 0, On = 1, Enabling = 2 };
// These are local safety bounds. Never change the kernel's timeout.
constexpr int64_t LeaseMs = 200, PrepareMs = 100, FailsafeMs = 3000;
constexpr uint64_t PeakFrames = 2; // CP3A vendor.primarydisplay.lhbm.frames_to_reach_peak_brightness
// FingerprintAuth 2.0 uses thousandths for the center and pixels for
// the radius. Mirror SensorIlluminationTask's integer truncation on the
// only display mode accepted by eligible(). Never accept raw pixel input.
struct PixelArea {
    uint32_t x, y, radius;
};
constexpr bool matchesPanelArea(uint32_t x, uint32_t y, uint32_t radius, PixelArea expected)
{
    return x < 1000 && y < 1000 && radius > 0 && radius < 300 &&
        uint64_t{x} * 1080 / 1000 == expected.x &&
        uint64_t{y} * 2400 / 1000 == expected.y &&
        radius == expected.radius;
}
struct Snapshot {
    char state[40]{};
    uint32_t op{}, global{}, timeout{}, local{};
    uint64_t sequence{};
    int64_t timestamp{};
};
inline bool eligible(const Snapshot &s)
{
    return std::strcmp(s.state, "On: 1080x2400@90\n") == 0 && s.op == 90 &&
        s.global == 0 && s.timeout == FailsafeMs && s.local <= Enabling && s.timestamp > 0;
}
enum class Step { Wait, Ready, Close };
inline Step evaluate(const Snapshot &s, const Snapshot &base, int64_t elapsed, bool live)
{
    if (!eligible(s) || elapsed < 0 || elapsed >= LeaseMs || (!live && elapsed >= PrepareMs) ||
        s.sequence < base.sequence || s.timestamp < base.timestamp || s.local == Off) return Step::Close;
    if (s.local == Enabling || s.timestamp == base.timestamp || s.sequence - base.sequence < PeakFrames)
        return live ? Step::Close : Step::Wait;
    return Step::Ready;
}

template<class Disable, class Confirm, class Clock, class Pause>
bool shutdownVerified(Disable disable, Confirm inactive, Clock clock, Pause pause)
{
    const auto start = clock();
    bool sent = false;
    for (int i = 0; i < 320; ++i) {
        if (!sent || i % 10 == 0) sent = disable();
        if (sent && inactive()) return true;
        const auto t = clock();
        if (start < 0 || t < start || t - start >= FailsafeMs + 100) break;
        pause();
    }
    return false;
}
}
