#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace nv12 {
constexpr size_t width = 640;
constexpr size_t height = 480;
constexpr size_t size = width * height * 3 / 2;

// AHardwareBuffer_lockPlanes exposes Y, Cb, Cr in that order, including
// separate views into padded, interleaved UV or VU chroma.
template<class Planes>
bool pack(const Planes &src, uint8_t *dst, size_t capacity)
{
    if (!dst || capacity != size || src.planeCount != 3) return false;
    for (unsigned i = 0; i < 3; ++i) {
        const auto &p = src.planes[i];
        const size_t columns = i ? width / 2 : width;
        if (!p.data || !(p.pixelStride == 1 || (i && p.pixelStride == 2)) ||
            p.rowStride < (columns - 1) * p.pixelStride + 1 || p.rowStride > 65536) {
            return false;
        }
    }
    const auto &y = src.planes[0];
    for (size_t row = 0; row < height; ++row) {
        std::memcpy(dst, static_cast<const uint8_t *>(y.data) + row * y.rowStride, width);
        dst += width;
    }
    for (size_t row = 0; row < height / 2; ++row) {
        for (unsigned c = 0; c < 2; ++c) {
            const auto &p = src.planes[c + 1];
            auto *base = static_cast<const uint8_t *>(p.data) + row * p.rowStride;
            for (size_t x = 0; x < width / 2; ++x) dst[x * 2 + c] = base[x * p.pixelStride];
        }
        dst += width;
    }
    return true;
}
} // namespace nv12
