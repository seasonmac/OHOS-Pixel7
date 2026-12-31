import unittest
from verify_window import verify


def report():
    lines = []
    for name in ('regular', 'resize', 'late'):
        for api in ('', ' es2'):
            lines.extend(['test='+name+' full'+api, 'renderer=Mali-G710', 'EGLImage verified'])
            if name != 'regular':
                for i in range(32):
                    size = '1080x2400' if i%8 in (0,1,2,7) else '2400x1080'
                    lines.append(f'frame={i} buffer={size} surface={size} expected={size}')
                lines.append('direct=24 fenced=24 blits=8')
            else:
                lines.append('direct=32 fenced=32 blits=0')
            lines.extend(['verified 32 windows', 'rc=0'])
    return '\n'.join(lines)


class NativeWindowTest(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(verify(report()),160)

    def test_reject_missing_direct_fence_or_unexpected_copy(self):
        for old, new in [('fenced=32','fenced=31'),('blits=0','blits=1'),('direct=24','direct=21'),
                         ('frame=3 buffer=2400x1080','frame=3 buffer=1080x2400'),
                         ('rc=0','rc=5'),('test=late','test=resize')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify(report().replace(old,new,1))
