import unittest
from tools.graphics.panel_stock import events, cadence, motion


class PanelTest(unittest.TestCase):
    def test_frequency(self):
        for step, expected in ((16605,False),(11111,True)):
            self.assertEqual(cadence([i*step for i in range(100)])['high_refresh'], expected)
        with self.assertRaises(ValueError):
            cadence([0,11111])

    def test_loss(self):
        raw = ('# entries-in-buffer/entries-written: 2/2\nERRORS 0 0\n'
               '1.100000: dsi_tx: type=0x05 length=1 last=1 delay=0 tx=[11]\n'
               '1.240000: irq_handler_entry: irq=420 name=exynos-crtc-0\nERRORS 0 0\nTRACE_CLOSED\n')
        self.assertEqual(events(raw), ([(1100000,'11')],[1240000]))
        for old,new in [('2/2','2/3'),('2/2','3/3'),('TRACE_CLOSED',''),('ERRORS 0','ERRORS 1')]:
            with self.assertRaises(ValueError):
                events(raw.replace(old,new))

    def test_active(self):
        log = ''
        for n,x in enumerate((850,200,850,200)):
            log += f'MOTION {n*2}.00 {x}\nNo Error\n'
            for i in range(100):
                for event in ('TE_INTERRUPT','DECON_FRAMEDONE'):
                    log += f'EDGE {n*2+i*.0166:.6f} {event}\n'
            log += 'MOTION_END\n'
        log += 'POST 90 90 0 0 0\n'
        self.assertEqual(motion(log)['DECON_FRAMEDONE']['median_us'],16600)
        with self.assertRaises(ValueError):
            motion(log.replace('No Error',''))
