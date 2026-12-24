import unittest
from tools.video.check_stream import check


class StreamTest(unittest.TestCase):
    def test_resume(self):
        lines = ['pid=45']
        for color in ['0,202,7', '13,28,249', '239,223,2', '254,48,243', '0,214,239']:
            lines.extend(['bytes='+color+',255', 'edges=800,800,800,800 bars=800 n=800'])
        for i in range(6):
            lines.extend(['DEC Normal, H264 Encoded Stream', f'356: {i*120} 0 0 0 0 0 0 0 1c8d0000.MFC-0'])
        lines.extend('12-25 05:00:11.000 45 46 I x: ' + msg for msg in [
            'OMX.Exynos.AVC.Decoder SetSurface=0', 'LocalIJK state=0', 'LocalIJK state=1',
            'LocalIJK state=2', 'OES swap=601 1920x1080 DMA-BUF', 'LocalIJK position=23800 total=24000',
            'LocalIJK state=4', 'LocalIJK state=4'])
        lines.append('DONE')
        for a,b in [(0,655360),(655360,1310720),(1310720,2106646)]:
            lines.extend([f'request start={a} end={b}',f'closed offset={b}'])
        raw = '\n'.join(lines+['SuspendDevice is called'])
        self.assertEqual(check(raw)[1], 23800)
        for a,b in [('start=655360', 'start=0'),('state=4', 'state=5'), ('254,48,243','239,223,2'),
                    ('swap=601','swap=121'),('23800','25000'),('356: 480','356: 360'),
                    ('45 46 I','44 46 I')]:
            with self.assertRaises(ValueError):
                check(raw.replace(a,b,1))

    def test_offline_timer(self):
        from tools.video.check_offline import check as offline
        rows = ['pid=23'] + [f'356: {n} 0 0 0 0 0 0 0 1c8d0000.MFC-0'
                             for n in (100,200,270,270,270,270)]
        rows.append('sample=6')
        rows.extend('date time 23 23 I JSAPP: LocalIJK '+msg for msg in
                    ('state=0','state=1','state=2','position=5800 total=24000','state=5'))
        ending = ['DONE', 'closed offset=655360', 'SuspendDevice is called']
        self.assertEqual(offline('\n'.join(rows+ending)), 5800)
        with self.assertRaises(ValueError):
            offline('\n'.join(rows + ['date time 23 23 I JSAPP: LocalIJK position=6800'] + ending))

    def test_gateway_gated_playback(self):
        from tools.video.check_wlan import check as wlan
        lines = ['pid=45','1.00 associated','2.00 disable','2.10 radio_off','2.20 down',
                 '3.20 enable','8.00 reassociated','8.20 gateway','same_ap']
        for i in range(7):
            lines.extend([f'sample={i+1}', 'DEC Normal, H264 Encoded Stream',
                          f'356: {i*90} 0 0 0 0 0 0 0 1c8d0000.MFC-0'])
        for color in ['239,223,2', '254,48,243', '0,214,239']:
            lines.extend(['bytes='+color+',255', 'edges=800,800,800,800 bars=800 n=800'])
        events = ['OMX.Exynos.AVC.Decoder SetSurface=0', 'LocalIJK state=0', 'LocalIJK state=1',
                  'LocalIJK state=2', 'OES swap=601 1920x1080 DMA-BUF']
        events += [f'LocalIJK position={n*1000} total=24000' for n in range(1,25)]
        events.append('LocalIJK state=4')
        lines.extend('12-25 05:00:11.000 45 46 I x: '+msg for msg in events)
        lines.append('DONE')
        for a,b in [(0,655360),(655360,1310720),(1310720,2106646)]:
            lines.extend([f'request start={a} end={b}', 'resume' if a else 'pause',f'closed offset={b}'])
        raw = '\n'.join(lines)
        self.assertEqual(wlan(raw)['gateway_ms'],5000)
        self.assertEqual(wlan(raw)['rollback_ms'],0)
        self.assertEqual(wlan(raw.replace('position=8000 ', 'position=6450 '))['rollback_ms'],550)
        clocks = ''.join(f'date time 45 46 I x: LocalIJK clock={i*1000} packets={i} cached=500\n' for i in range(1,25))
        fixed = raw.replace('DONE', clocks+'DONE').replace('clock=8000 ', 'clock=6450 ')
        self.assertEqual(wlan(fixed, fixed=True)['raw_rollback_ms'],550)
        samples = ''.join(f'sample={i+1}\nDEC Normal, H264 Encoded Stream\n'
                          f'356: {i*90} 0 0 0 0 0 0 0 1c8d0000.MFC-0\n' for i in range(7,10))
        outage = fixed.replace(
            'bytes=239',samples+'bytes=239').replace(
            'closed offset=655360','listener down\nclosed offset=655360\nlistener up')
        self.assertEqual(wlan(outage, fixed=True, outage=True)['irq_delta'],810)
        for bad in [fixed, outage.replace('listener down',''), outage.replace('listener up',''),
                    outage.replace('request start=655360','request start=0')]:
            with self.assertRaises(ValueError):
                wlan(bad, fixed=True, outage=True)
        with self.assertRaises(ValueError):
            wlan(outage, fixed=True)
        self.assertEqual(wlan(raw.replace('8.00 reassociated','8.32 reassociated'))['gateway_ms'],5000)
        with self.assertRaises(ValueError):
            wlan(fixed.replace('packets=2 ', 'packets=1 '), fixed=True)
        with self.assertRaises(ValueError):
            wlan(raw, fixed=True)
        with self.assertRaises(ValueError):
            wlan(fixed.replace('position=8000 ', 'position=6450 '), fixed=True)
        for key in ['radio_off','same_ap','reassociated','gateway','pause','resume','swap=601',
                    'state=4','bytes=254','closed offset=2106646']:
            with self.assertRaises(ValueError):
                wlan(raw.replace(key,'missing'))

    def test_manual_seek(self):
        from tools.video.check_seek import check as seek
        events = ['LocalIJK state=2','LocalIJK seek=2000','LocalIJK position=11750 total=24000',
                  'IjkPlayer onSeekComplete']
        events += [f'LocalIJK position={i*1000+990} total=24000' for i in range(2,24)]
        events.append('LocalIJK state=4')
        raw = 'pid=18\nsample=9\n' + ''.join('date time 18 18 I '+e+'\n' for e in events)+'DONE\n'
        self.assertEqual(seek(raw),(11750,2990,23990))
        for marker in ['onSeekComplete','seek=2000','state=4','position=2990 ']:
            with self.assertRaises(ValueError):
                seek(raw.replace(marker,'missing'))
