import unittest

from tools.graphics.check import check

NATIVE = """EGL OpenHarmony 1.5 OpenHarmony EGL
GL Mali-G710 OpenGL ES 3.2 driver
RGB565 verified 4 x 64 x 64
RGB10_A2 verified 4 x 64 x 64
RGBA16F verified 4 x 64 x 64
GLES verified 32 x 256 x 256 RGBA8
gles-rc=0
Vulkan Mali-G710 1.4
Vulkan compute verified 8 x 1080 x 2400 RGBA8
vk-rc=0"""
WEB = '\n'.join(f'12-24 12:30:0{i}.100  15  16 I A01200/DevProbe: DevProbeGL '
                f'{api} PASS 8x64x64 Mali-G710'
                for i, api in enumerate(['webgl', 'webgl2'] * 3))


class GraphicsTest(unittest.TestCase):
    def test_complete(self):
        check(NATIVE, WEB)

    def test_bad_capture(self):
        for native in [NATIVE[:-1], NATIVE.replace('RGBA16F', 'RGBA8'),
                       NATIVE.replace('Mali-G710', 'software')]:
            with self.assertRaises(ValueError):
                check(native, WEB)
        for web in [WEB.replace('PASS', 'FAIL', 1), WEB.replace(' 15 ', ' 17 ', 1),
                    WEB.replace('webgl2', 'webgl'), WEB.replace('00.100', '01.100')]:
            with self.assertRaises(ValueError):
                check(NATIVE, web)
