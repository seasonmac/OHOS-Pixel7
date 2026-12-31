import unittest

from tools.camera.dma import check


def fixture():
    boot = '01234567-1234-1234-1234-123456789abc'
    rows = ['FileTransfer finish, Size:1', 'a'*64+'  /data/local/tmp/camlist.12345678/dma', boot, '965']
    for _ in range(3):
        for fmt,stride,size in [('NV12',1280,1384448), ('RGBA8',5120,3686400)]:
            rows.append(f'format={fmt} width=1280 height=720 stride={stride} bytes={size}')
            for i,name in enumerate(['csi','g3aa','itp','mcsc'],1):
                rows.append(f'node={name} id={i} type=2 blocks=2 clocks=1 import=0 valid=1 release=0 idle=1 close=0')
            rows.append(f'format_end={fmt} unref=0')
        rows.append('rc=0')
    return '\n'.join(rows+['965',boot])


class CameraDMATest(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(check(fixture())['imports'],24)

    def test_reject(self):
        for old,new in [('import=0','import=-5'), ('valid=1','valid=0'), ('release=0','release=-1'),
                        ('idle=1','idle=0'), ('unref=0','unref=1'), ('1384448','1200000'),
                        ('965','966'), ('01234567','11234567'), ('id=2','id=1'), ('csi','itp')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(fixture().replace(old,new,1))
        with self.assertRaises(ValueError):
            check(fixture().split('rc=0')[0])
