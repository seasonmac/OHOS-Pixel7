import unittest
from verify import validate

FRAME = 'PantherVK bind rc=0 pitch=4352\nPantherVK::Submit\nRSScreenRenderNodeDrawable Flush\n'

class FrameTest(unittest.TestCase):
    def test_padding(self):
        self.assertEqual(validate(FRAME + FRAME.replace('4352','4320')), 2)

    def test_errors(self):
        for trace in ['', FRAME.replace('rc=0','rc=6'), FRAME.replace('4352','4096'),
                      FRAME.replace('PantherVK::Submit',''), FRAME+'Panther worker kind=6',
                      FRAME+'RSScreenRenderNodeDrawable Flush', FRAME+'PantherVK device lost']:
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                validate(trace)

    def test_geometry(self):
        landscape = FRAME.replace('4352','9600 size=2400x1080')
        self.assertEqual(validate(landscape), 1)
        for bad in ('9596 size=2400x1080', '4352 size=1080x0', '4352 size=1080x8193'):
            with self.assertRaises(ValueError):
                validate(FRAME.replace('4352',bad))
