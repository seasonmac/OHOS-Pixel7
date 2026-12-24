import unittest

from tools.graphics.present.soak import metrics


def log():
    prefix = '12-25 time 10 20 I A01200/DevPresent: '
    rows = ['boot', 'pid=10', 'focused', prefix+'gpu=Mali-G710 target=1080x2292',
            prefix+'swap=1080x2292 format=37 images=4', prefix+'first_us=50000']
    for i in range(1,61):
        rows.extend([f'sample {i} {i*5} 268 300000000 202000','VmRSS: 230000 kB','Threads: 12'])
        for j in range(5):
            frame = 300*i + j
            rows.append(f'scan {frame*16600} {(frame-5)%480+1} 12500 800 {frame}')
        line = prefix+f'batch={i*300} us={i*5000000} p95=19000 max=31000 slow=1 stalls=0'
        rows.extend([line,line])
    return '\n'.join(rows+[prefix+'presented=18000 period=16600000','DONE','SuspendDevice is called'])


class VulkanSoakTest(unittest.TestCase):
    def test_continuous(self):
        result = metrics(log())
        self.assertEqual(result['frames'],18000)
        self.assertEqual(result['scans'],300)
        self.assertEqual(result['slow'],60)
        self.assertEqual(result['p95_us_by_batch'],[19000]*5)

    def test_reject(self):
        for a,b in [('298866400 240 ', '298866400 241 '),('batch=300 ', 'batch=600 '),('batch=600 ', 'batch=0 '),
                    ('scan 4980000 296 ', 'scan 4980000 -1 '),
                    ('scan 4980000 296 ', 'scan 4980000 300 '),
                    ('sample 25 ', 'sample 26 '), ('pid=10', 'pid=20'),
                    ('max=31000','max=70000'),('period=16600000','period=0'),
                    ('images=4','images=3'),('DONE','partial'),('focused','failed line=12'),
                    ('12500 800 303','12500 800 300')]:
            with self.subTest(a=a,b=b), self.assertRaises(ValueError):
                metrics(log().replace(a,b))

    def test_partial(self):
        partial = log().split('sample 20 ')[0]
        self.assertEqual(metrics(partial,False)['frames'],5700)
        with self.assertRaises(ValueError):
            metrics(partial)
