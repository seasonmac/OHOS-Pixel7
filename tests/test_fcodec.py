import unittest
from tools.video.check_fcodec import verify


class FactoryTest(unittest.TestCase):
    def test_surface_seek(self):
        ref = [bytes([i % 256]) * 72 for i in range(720)]

        def frames(a, b):
            return ''.join(f'frame {i} {round(i*1000000/30)} {ref[i].hex()}\n' for i in range(a, b))

        log = ('356: 0 0 0 0 0 0 0 0 MFC-0\nDEC Normal, HEVC Encoded Stream\nrc=0\n'
               'capability\nmain10 rejected\nsurface\nstarted\nsurface stride=1920 size=3112960 fmt=24 ts=0\n'
               + frames(0, 377) + 'flush sent=394 restart=360\n' + frames(360, 720)
               + 'done\n356: 769 0 0 0 0 0 0 0 MFC-0\nnum_inst: 0,')
        self.assertEqual(verify(log, ref, 'seek'), (769, 737))
        for old, new in [('HEVC', 'H264'), ('sent=394', 'sent=377'), ('main10 rejected', ''),
                         ('restart=360', 'restart=0'), ('fmt=24', 'fmt=25'), ('frame 719', 'frame 718'),
                         ('frame 360 12000000', 'frame 360 0'), ('33333 01', '33333 02'), ('done', 'fail')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify(log.replace(old, new), ref, 'seek')
