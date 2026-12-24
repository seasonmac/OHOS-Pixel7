#ifndef PANTHER_HAPTIC_PRESETS_H
#define PANTHER_HAPTIC_PRESETS_H
#include <cstdint>
#include <string>

namespace PantherHaptics {
struct Preset {
    const char *name;
    uint16_t durationMs;
    uint16_t peak;
    uint16_t Magnitude(uint16_t percent) const
    {
        if (!percent || percent > 100) return 0;
        return (peak * percent + 99U) / 100U;
    }
};

// CS40L26 FF_SINE, 6 ms per cycle. Remain within the tested time-mode peak.
inline const Preset *Find(const std::string &id)
{
    static constexpr Preset effects[] = {
        {"haptic.effect.soft", 48, 24},
        {"haptic.effect.hard", 72, 48},
        {"haptic.effect.sharp", 24, 42},
    };
    for (const auto &effect : effects) {
        if (id == effect.name) return &effect;
    }
    return nullptr;
}
}
#endif
