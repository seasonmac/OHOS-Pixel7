from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.graphics.present.pacing import panel_intervals, stages, summarize, verify_floor


def blocks(mode):
    return [f'early={mode} start={j}' + ' 1000,13000,1400,300,900'*10
            for j in range(120, 360, 10)]


class PresentPacingTest(unittest.TestCase):
    def test_stages_reconcile_every_interval(self):
        for mode in range(3):
            rows = stages(blocks(mode), mode, [16600]*238)
            self.assertEqual(len(rows), 238)
            report = summarize(rows + [(12000, 16000, 1300, 300, 900)])
            self.assertEqual(report['n'], 239)
            self.assertEqual(report['long_25ms'], 1)
            self.assertEqual(report['stages']['previous_fence_and_loop']['slow_gt_10ms'], 1)
            self.assertEqual(report['stages']['vsync_wait']['slow_median_us'], 16000)
            self.assertEqual(report['stages']['acquire']['slow_gt_10ms'], 0)

    def test_reject_incomplete_or_misattributed_timings(self):
        lines = blocks(1)
        for bad in [lines[:-1], blocks(0), blocks(2), lines[::-1], [lines[0]] + lines[:-1],
                    [lines[0].replace('13000', '12999')] + lines[1:],
                    [lines[0].replace('1400,300', '-100,1800')] + lines[1:]]:
            with self.assertRaises(ValueError):
                stages(bad, 1, [16600]*238)

    def test_reject_unconfirmed_frequency_change_or_cleanup(self):
        changed = 'FLOOR 400000\nRESTORED 202000\n'
        report = {'gpu_khz': [202000,400000,400000]}
        verify_floor(changed, report, True)
        for text in [changed*2, 'FLOOR 400000\n', changed.replace('202000', '400000')]:
            with self.assertRaises(ValueError):
                verify_floor(text, report, True)
        with self.assertRaises(ValueError):
            verify_floor(changed, {'gpu_khz': [202000]*3}, True)

    def test_overlapping_panel_samples_require_contiguous_te(self):
        header = ('12-25 11:00:00.000 42 50 I A01200/DevPace: window=1000000,1049800\n'
                  '12-25 11:00:00.000 42 50 I A01200/DevPresent: us[120]= 300 450\n'
                  '12-25 11:00:00.000 42 50 I A01200/DevPresent: us[348]= 46000 50100\n')
        pulses = 'TE 1.000000 9\nTE 1.016600 10\nTE 1.033200 11\nTE 1.049800 12\n'
        done = 'DONE_US 1.005000\nDONE_US 1.038200\n'
        text = header + pulses + done + pulses + done
        self.assertEqual(panel_intervals(text, '42'), ([33200], 60.24))
        for bad in (text.replace('TE 1.016600 10\n', ''), text.replace('50100', '50000'),
                    text.replace(done, ''), text.replace('42 50', '43 50')):
            with self.assertRaises(ValueError):
                panel_intervals(bad, '42')

    def test_floor_restored_after_sample_error(self):
        script = Path(__file__).resolve().parents[1]/'tools/graphics/present/gpu-sample.sh'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, data in [('type','G3D'), ('temp','43000'), ('scaling_min_freq','202000'),
                               ('scaling_max_freq','848000'), ('available_frequencies','202000 400000'),
                               ('cur_freq','400000'), ('utilization','20')]:
                (root/name).write_text(data+'\n')
            code = (script.read_text().replace('/sys/devices/platform/28000000.mali', '.')
                    .replace('/sys/class/devfreq/17000010.devfreq_mif', '.')
                    .replace('/sys/class/thermal/thermal_zone*', '.')
                    .replace('/proc/uptime', 'cur_freq'))
            # Fail while the higher floor is active.
            proc = subprocess.run(['bash','-c','floor=400000\nsleep() { return 1; }\n'+code],
                                  cwd=tmp, text=True, capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('FLOOR 400000', proc.stdout)
            self.assertIn('RESTORED 202000', proc.stdout)
            self.assertEqual((root/'scaling_min_freq').read_text(), '202000\n')


class GrayPacingTest(unittest.TestCase):
    def test_display_and_app_samples_are_independent(self):
        from tools.graphics.present.gray_pacing import aggregate
        intervals = [(1000, 13000, 11000, 200, 400), (100, 300, 10500, 220, 500)]
        report = aggregate(intervals, [16600, 33200, 16600])
        self.assertEqual(report['n'], 2)
        self.assertEqual(report['slow_pct'], 50)
        self.assertEqual(report['stages']['acquire']['gt_10ms'], 2)
        self.assertEqual(report['stages']['acquire']['slow_gt_10ms'], 1)
        self.assertEqual(report['display']['n'], 3)
        self.assertEqual(report['display']['slow_pct'], 33.33)
