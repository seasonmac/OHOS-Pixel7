"""Build and check the exact portrait bounds expression used in the FCodec patch."""
from pathlib import Path
import subprocess
import unittest


class HevcBounds(unittest.TestCase):
    def test_surface_defaults(self):
        patch = Path(__file__).resolve().parents[1]/'ports/phone/fcodec/fcodec.cpp.patch'
        lines = patch.read_text().splitlines()
        start, = [i for i, line in enumerate(lines) if 'constexpr int32_t mfcHevcSurfaceCount' in line]
        block = [line[1:] for line in lines[start-3:start+4] if not line.startswith('-')]
        program = """
#include <cstdint>
#include <string_view>
struct Format {
    int count;
    constexpr void PutIntValue(int, int value) { count = value; }
};
struct SurfaceInfo { const int *surface; };
namespace FMTKey { constexpr int REQUIRED_OUT_BUFFER_CNT = 1; }
constexpr int DEFAULT_OUT_SURFACE_CNT = 4;
constexpr int count(std::string_view codecName_, bool hasSurface, bool isOutBufSetted_) {
    Format format_{6};
    SurfaceInfo sInfo_{hasSurface ? &format_.count : nullptr};
""" + '\n'.join(block) + """
    return format_.count;
}
constexpr auto hevc = "OMX.Exynos.HEVC.Decoder";
static_assert(count(hevc, true, false) == 8);
static_assert(count(hevc, true, true) == 6);
static_assert(count(hevc, false, false) == 6);
static_assert(count("OMX.Exynos.AVC.Decoder", true, false) == 4);
"""
        subprocess.run(['c++', '-std=c++17', '-fsyntax-only', '-x', 'c++', '-'], input=program, text=True, check=True)

    def test_bounds(self):
        root = Path(__file__).resolve().parents[1]/'ports/phone/fcodec'
        lines = (root/'fcodec.cpp.patch').read_text().splitlines()
        start, = [i for i, s in enumerate(lines) if 'CHECK_AND_RETURN_RET_LOG(std::max(width_, height_)' in s]
        expr = lines[start].split('RET_LOG(', 1)[1] + lines[start+1][1:].strip().removesuffix('&&')
        source = '#include <algorithm>\nconstexpr bool valid(int width_, int height_) { return ' + expr + '; }\n'
        for w, h, ok in ((1920, 1080, True), (720, 1280, True), (1080, 1920, True),
                         (1280, 1280, False), (1922, 720, False), (720, 1922, False),
                         (720, 1279, False), (1079, 1920, False), (3840, 2160, False)):
            source += f'static_assert(valid({w},{h}) == {str(ok).lower()});\n'
        subprocess.run(['c++', '-std=c++17', '-fsyntax-only', '-x', 'c++', '-'], input=source, text=True, check=True)
        self.assertIn('mfc.supportSwapWidthHeight = true;', (root/'fcodec_capability_register.cpp.patch').read_text())


if __name__ == '__main__':
    unittest.main()
