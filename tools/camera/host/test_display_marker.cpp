// c++ -std=c++17 tools/camera/host/test_display_marker.cpp -o /tmp/test-marker && /tmp/test-marker
#include "display_marker.h"
#include <cassert>

int main()
{
    static uint8_t pixels[640 * 480 * 3 / 2];
    assert(!panther::displayMarker(pixels, 2, 0));
    assert(!panther::displayMarker(pixels, 1, 8));
    for (unsigned camera = 0; camera < 2; ++camera) {
        for (unsigned frame = 0; frame < 8; ++frame) {
            assert(panther::displayMarker(pixels, camera, frame));
            for (unsigned y = 0; y < 480; ++y) {
                for (unsigned x = 0; x < 640; ++x) {
                    unsigned bar = (camera ? 639 - x : x) / 160;
                    uint8_t expected = bar < 2 ? (bar ? 96 : 40) : (bar == 2 ? 160 : 216);
                    if (224 <= x && x < 416 && 144 <= y && y < 336)
                        expected = x < 320 ? (y < 240 ? 235 : 160) : (y < 240 ? 16 : 90);
                    if (160 <= x && x < 480 && 352 <= y && y < 392)
                        expected = (x - 160) / 40 == frame ? 235 : 16;
                    assert(pixels[y * 640 + x] == expected);
                }
            }
            for (unsigned i = 640 * 480; i < sizeof(pixels); ++i) assert(pixels[i] == 128);
        }
    }
}
