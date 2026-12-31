// c++ -std=c++17 -Wall -Wextra -Werror tools/camera/nv12_test.cpp -o /tmp/test-nv12 && /tmp/test-nv12
#include "nv12.h"
#include <cassert>
#include <vector>
#ifdef __linux__
#include "nv12_fd.h"
#include <sys/mman.h>
#include <unistd.h>
#endif

namespace {
struct Plane {
    uint8_t *data;
    size_t pixelStride, rowStride;
};
struct Planes {
    unsigned planeCount;
    Plane planes[3];
};

void Check(bool packed, bool vu)
{
    constexpr size_t yPitch = 704;
    const size_t uvPitch = packed ? 704 : 352;
    const size_t stride = packed ? 2 : 1;
    std::vector<uint8_t> y(yPitch * 480, 0xaa), uv(uvPitch * 240, 0xbb), v(352 * 240, 0xcc);
    Planes src{3, {{y.data(), 1, yPitch}, {uv.data() + vu, stride, uvPitch},
        {packed ? uv.data() + !vu : v.data(), stride, uvPitch}}};
    for (unsigned p = 0; p < 3; ++p) {
        auto &plane = src.planes[p];
        for (size_t row = 0; row < (p ? 240 : 480); ++row) {
            for (size_t col = 0; col < (p ? 320 : 640); ++col) {
                plane.data[row * plane.rowStride + col * plane.pixelStride] = (p * 61 + row + col) & 255;
            }
        }
    }
    std::vector<uint8_t> output(nv12::size + 2, 0xfe);
    auto *dst = output.data() + 1;
    assert(nv12::pack(src, dst, nv12::size));
    assert(output.front() == 0xfe && output.back() == 0xfe);
    for (size_t row = 0; row < 480; ++row) {
        for (size_t col = 0; col < 640; ++col) assert(*dst++ == ((row + col) & 255));
    }
    for (size_t row = 0; row < 240; ++row) {
        for (size_t col = 0; col < 320; ++col) {
            assert(*dst++ == ((61 + row + col) & 255));
            assert(*dst++ == ((122 + row + col) & 255));
        }
    }
    dst = output.data() + 1;
    *dst = 0xff;
    assert(!nv12::pack(src, dst, nv12::size - 1));
    assert(!nv12::pack(src, dst, nv12::size + 1));
    assert(!nv12::pack(src, nullptr, nv12::size));
    src.planeCount = 2;
    assert(!nv12::pack(src, dst, nv12::size));
    src.planeCount = 3;
    src.planes[2].pixelStride = 0;
    assert(!nv12::pack(src, dst, nv12::size));
    src.planes[2].pixelStride = stride;
    src.planes[2].rowStride = 1;
    assert(!nv12::pack(src, dst, nv12::size));
    src.planes[2].data = nullptr;
    src.planes[2].rowStride = uvPitch;
    assert(!nv12::pack(src, dst, nv12::size));
    assert(*dst == 0xff);
}
} // namespace

int main()
{
    static_assert(nv12::size == 460800);
    Check(false, false);
    Check(true, false);
    Check(true, true);
#ifdef __linux__
    assert(!nv12::validTarget(-1));
    for (size_t bytes : {nv12::size - 1, nv12::size, nv12::size + 1}) {
        int fd = memfd_create("test-nv12", MFD_ALLOW_SEALING | MFD_CLOEXEC);
        assert(fd >= 0 && ftruncate(fd, bytes) == 0);
        assert(!nv12::validTarget(fd));
        assert(fcntl(fd, F_ADD_SEALS, F_SEAL_GROW | F_SEAL_SHRINK) == 0);
        assert(nv12::validTarget(fd) == (bytes == nv12::size));
        assert(fcntl(fd, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_SEAL) == 0);
        assert(!nv12::validTarget(fd));
        close(fd);
    }
#endif
}
