#pragma once
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <poll.h>
#include <unistd.h>

namespace panther::nv12queue {
constexpr int Width = 640, Height = 480;
constexpr size_t Bytes = Width * Height * 3 / 2;
struct Plane {
    uint64_t offset;
    uint32_t pitch;
    bool Fits(uint64_t size, uint32_t rows) const
    {
        return pitch >= Width && offset <= size &&
            uint64_t(rows - 1) * pitch + Width <= size - offset;
    }
};
struct Layout {
    Plane y, uv;
    bool Valid(uint64_t size) const
    {
        return y.Fits(size, Height) && uv.Fits(size, Height / 2) &&
            y.offset + uint64_t(Height - 1) * y.pitch + Width <= uv.offset;
    }
    bool Transfer(uint8_t *addr, size_t size, const uint8_t *packed, size_t bytes, bool compare,
                  bool swapChroma = false) const
    {
        if (!addr || !packed || bytes != Bytes || !Valid(size)) return false;
        for (int i = 0; i < Height * 3 / 2; ++i) {
            const Plane &plane = i < Height ? y : uv;
            auto row = addr + plane.offset + uint64_t(i % Height) * plane.pitch;
            if (swapChroma && i >= Height) {
                if (compare) return false; // comparisons take expected bytes in Surface order
                for (int x = 0; x < Width; x += 2) {
                    row[x] = packed[x + 1];
                    row[x + 1] = packed[x];
                }
            } else if (compare) {
                if (std::memcmp(row, packed, Width)) return false;
            } else {
                std::memcpy(row, packed, Width);
            }
            packed += Width;
        }
        return true;
    }
};

// Surface's int overload duplicates the fence. Consume that descriptor exactly once.
inline bool WaitAndClose(int fd, int timeoutMs = 1000)
{
    if (fd < 0) return fd == -1;
    using namespace std::chrono;
    const auto deadline = steady_clock::now() + milliseconds(timeoutMs);
    pollfd event {fd, POLLIN, 0};
    int result;
    do {
        auto remaining = ceil<milliseconds>(deadline - steady_clock::now()).count();
        result = poll(&event, 1, remaining > 0 ? int(remaining) : 0);
    } while (result < 0 && errno == EINTR && steady_clock::now() < deadline);
    close(fd);
    return result == 1 && event.revents == POLLIN;
}
} // namespace panther::nv12queue
