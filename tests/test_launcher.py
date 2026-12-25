from pathlib import Path
import subprocess
import unittest

from tools.graphics.launcher import intervals, parse, summary


def fixture():
    lines = ['boot', 'activeMode: 1080x2400, refreshRate=90']
    for i in range(1, 7):
        focus = ['EntryView  0  42  2  other', 'Focus window: 2']
        lines.extend([f'ROUND {i} 42 88', *focus, f'BEFORE {i}.00 100 200 90 123 VmRSS:  500 kB', 'No Error'])
        for j in range(-1, 45):
            us = i*1000000+550000+j*16600
            t = f'{us//1000000}.{us%1000000:06d}'
            lines.extend([f'< {t}> TE_INTERRUPT te cnt({100+j})', f'< {t}> DECON_FRAMEDONE', str(us*1000)])
        lines.extend([f'AFTER {i+1}.40 184 284 90 123 VmRSS:  501 kB', *focus])
    return '\n'.join(lines+['DONE', 'RESTORED 90', 'SuspendDevice is called'])


class LauncherTest(unittest.TestCase):
    def test_fresh_boot_event_filter(self):
        source = (Path(__file__).resolve().parents[1] / 'tools/graphics/launcher-device.sh').read_text()
        script = source.split("sed -nE 's/^< ", 1)[1].split("' ", 1)[0]
        sample = ('<   206.432914>         TE_INTERRUPT\tte cnt(8854)\n'
                  '<    17.123456>  PREPARE_FB private-payload\n'
                  '< 12345.456789>  DECON_FRAMEDONE\n'
                  '<  1234.678901>  PLANE_UPDATE private-payload\n')
        rows = subprocess.check_output(['sed', '-nE', 's/^< ' + script], input=sample, text=True)
        self.assertEqual(rows.splitlines(), ['< 206.432914>         TE_INTERRUPT\tte cnt(8854)',
                                             '< 17.123456>  PREPARE_FB', '< 12345.456789>  DECON_FRAMEDONE'])

    def test_window_deduplication(self):
        values = [0, 550000, 550000, 1250000, 1300000]
        self.assertEqual(intervals(reversed(values), 0), [700000])
        with self.assertRaises(ValueError):
            intervals([600000, 640000], 0)

    def test_measured_refresh(self):
        row = parse(fixture(), 90)
        self.assertEqual(row['te_hz'], 60.24)
        self.assertEqual(row['dpu']['n'], 252)
        self.assertEqual(row['composer'], row['dpu'])
        self.assertEqual(summary([16600]*18+[24900,33200], 16600),
                         dict(n=20, p95_ms=24.9, max_ms=33.2, long=1, long_pct=5.0))

    def test_reject_bad_run(self):
        for old in ['te cnt(115)', 'No Error', 'RESTORED 90', 'Focus window: 2',
                    '90 123', 'ROUND 3 42 88', 'DECON_FRAMEDONE']:
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse(fixture().replace(old, 'missing', 1 if old != 'DECON_FRAMEDONE' else -1), 90)

    def test_pipeline_and_missing_done(self):
        log = fixture()
        with self.assertRaisesRegex(ValueError, 'missing stage'):
            parse('PIPELINE_V1\n'+log, 90)
        lines = []
        for line in log.splitlines():
            if line.endswith(' DECON_FRAMEDONE'):
                us = round(float(line.split()[1][:-1])*1e6)
                for delta, kind in [(-12000, 'PREPARE_FB'), (-11990, 'ATOMIC_COMMIT'),
                                    (-11980, 'ATOMIC_BEGIN'), (-11900, 'ATOMIC_FLUSH'),
                                    (-5000, 'DECON_FRAMESTART'), (20, 'DSIM_FRAMEDONE')]:
                    t = us+delta
                    lines.append(f'< {t//1000000}.{t%1000000:06d}> {kind}')
                if us == 1716000:
                    continue
            lines.append(line)
        row = parse('\n'.join(lines), 90)
        stages = row['pipeline']
        self.assertEqual(stages['commit_before_done'], 0)
        self.assertEqual(stages['start_done_median_us'], 5000)
        self.assertEqual(stages['unmatched'], 1)
        self.assertEqual(stages['dsim']['long'], 0)
        self.assertEqual(stages['start']['long'], 0)
        self.assertEqual(stages['gaps'], [dict(round=1, offset_us=699400, gap_us=33200,
                                              starts=2, dsim=2)])
