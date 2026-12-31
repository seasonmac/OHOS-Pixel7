#pragma once
#include <cstdint>
#include <cstring>

namespace panther {
// Packed 640x480 NV12. Neutral chroma also survives the queue's NV21 swap.
// The center marker stays fixed across cameras. Reversing the *background*
// only lets a consumer distinguish a front frame from a mirrored rear one.
inline bool displayMarker(uint8_t (&data)[640 * 480 * 3 / 2], unsigned camera, unsigned frame)
{
    if (camera > 1 || frame >= 8) return false;
    constexpr uint8_t bars[] = {40, 96, 160, 216};
    constexpr uint8_t center[2][2] = {{235, 16}, {160, 90}};
    for (unsigned y = 0; y < 480; ++y) {
        auto *row = data + 640 * y;
        for (unsigned x = 0; x < 4; ++x)
            std::memset(row + 160 * x, bars[camera ? 3 - x : x], 160);
        if (y >= 144 && y < 336) {
            std::memset(row + 224, center[y >= 240][0], 96);
            std::memset(row + 320, center[y >= 240][1], 96);
        } else if (y >= 352 && y < 392) {
            std::memset(row + 160, 16, 320);
            std::memset(row + 160 + 40 * frame, 235, 40);
        }
    }
    std::memset(data + 640 * 480, 128, 640 * 480 / 2);
    return true;
}
} // namespace panther
