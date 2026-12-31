from contextlib import redirect_stdout
from io import StringIO
import unittest

from tools.video.check_panel_path import calibrate, match


class PanelPathTest(unittest.TestCase):
    def test_two_refresh_periods(self):
        events = []
        for i in range(500):
            start = 2000000 + i*33200
            done = start + 5000
            t = start - 8400
            read = done - 8400 + (80 if i%2 else -80)
            events.extend([
                f'dpu {start-8050} PREPARE_FB {i%4+1}',
                f'dpu {start-8000} ATOMIC_COMMIT 0',
                f'dpu {start-10} TE_INTERRUPT 0',
                f'dpu {start} DECON_FRAMESTART 0',
                f'dpu {done} DECON_FRAMEDONE 0',
                f'dpu {start+16590} TE_INTERRUPT 0',
                f'scan {t} {i+1} 2000 5100 {50+i+i%2}',
                f'buffer {t} {(i+1)%4+1} {read-5} {read+5}',
            ])
        text = '\n'.join(events)
        with redirect_stdout(StringIO()):
            pairs, ids, shift = match(text)
        self.assertEqual(len(ids), 498)
        self.assertEqual(set(pairs), {(33200, 33200, 33200, 2)})
        self.assertEqual(shift, 8400)
        for a,b in [('TE_INTERRUPT', 'other'), ('PREPARE_FB 1', 'PREPARE_FB 2'),
                    ('buffer ', 'unknown '), (' 5100 50\n', ' 5100 55\n')]:
            with self.assertRaises(ValueError):
                match(text.replace(a,b))

    def test_ambiguous_counter_alignment(self):
        with self.assertRaises(ValueError):
            calibrate([100, 200, 300], [(10, 99, 101)])
