"""Regression checks for the device trace filter and HAP/RS time joins."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.graphics.present.queue_check import Span, align, correlate, parse_spans


class QueueTraceTest(unittest.TestCase):
    def test_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'filter'
            source = Path(__file__).resolve().parents[1] / 'tools/graphics/present/queue_trace.c'
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', str(source), '-o', str(binary)], check=True)
            events = [
                (1210, 'B|1038|H:AcquireBuffer name: PRIVATE queueId: 44|M0538'),
                (1038, 'B|1038|H:ReleaseBuffer name: PRIVATE queueId: 44 buffer seq: 9'),
                (1210, 'B|1038|H:acquire buffer sequence: 7 desiredPresentTimestamp: 0'),
                (1210, 'E|1038|'),
                (1038, 'E|1038|'),
                (1210, 'E|1038|'),
                (2000, 'B|2000|H:RequestBuffer name: PRIVATE queueId: 45'),
                (2000, 'E|2000|'),
                (1210, 'B|1038|H:DropBuffer name: PRIVATE queueId: 44 buffer seq: 8'),
                (1210, 'E|1038|'),
            ]
            raw = '# entries-in-buffer/entries-written: 10/10   #P:8\n' + ''.join(
                f' <...>-{tid}   (-------) [006] .....  1.00000{i}: tracing_mark_write: {event}\n'
                for i, (tid, event) in enumerate(events))
            result = subprocess.run([binary, '1038'], input=raw, capture_output=True, text=True, check=True)
            self.assertNotIn('PRIVATE', result.stdout)
            queues, rs, pending = parse_spans(result.stdout + 'QCLOSED 1038\n')
            self.assertEqual((rs, pending), (1038, 0))
            self.assertEqual(dict(queues), {44: [Span('L', 9, 1000001, 1000004, 1038),
                                                 Span('A', 7, 1000000, 1000005, 1210),
                                                 Span('D', 8, 1000008, 1000009, 1210)]})
            bad = subprocess.run([binary, '1038'], input=raw.replace('10/10', '9/10'),
                                 capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            with self.assertRaisesRegex(ValueError, 'overwritten'):
                parse_spans(bad.stdout + 'QCLOSED 1038\n')

    def test_matching(self):
        windows = [(0, 20, 25, 30)]
        spans = [Span('R', 0, 2, 19, 1), Span('L', 7, 16, 21, 2), Span('F', 7, 26, 28, 1),
                 Span('A', 7, 35, 36, 2), Span('L', 7, 53, 54, 2)]
        _, pairs = align({44: spans}, windows, 1)
        rows = correlate(spans, pairs, windows)
        self.assertEqual(rows[0]['delay_to_release'], 14)
        self.assertEqual(rows[0]['hold'], 27)
        self.assertEqual(rows[0]['flush_to_acquire'], 9)
        with self.assertRaisesRegex(ValueError, 'unique'):
            align({44: spans, 45: spans}, windows, 1)
        with self.assertRaisesRegex(ValueError, 'reused'):
            correlate(spans + [Span('F', 7, 41, 42, 1)], pairs, windows)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            correlate(spans + [Span('D', 7, 42, 43, 1)], pairs, windows)
        with self.assertRaisesRegex(ValueError, 'subsequent'):
            correlate(spans[:-1], pairs, windows)

    def test_display_cycles(self):
        from tools.graphics.present.fence_check import cycles, summarize
        raw = """DMA signaled mali 24 9 90
DMA signaled exynos 2 5 100
DMA init exynos 2 6 20100
DMA wait_start mali 24 9 20200
DMA wait_end mali 24 9 20203
DMA signaled exynos 2 6 33100"""
        rows = cycles(raw, 100, 33100)
        self.assertEqual(summarize(rows)['late_init'], 1)
        self.assertEqual(rows[0]['wait'], 3)
        with self.assertRaisesRegex(ValueError, 'wait pair'):
            cycles(raw.replace('wait_end mali 24', 'wait_end mali 25'), 100, 33100)
        with self.assertRaisesRegex(ValueError, 'sequence'):
            cycles(raw.replace('init exynos 2 6', 'init exynos 2 7'), 100, 33100)

    def test_clock_fit(self):
        from tools.graphics.present.fence_check import compare_clock
        raw = ''.join(f'DECON_FRAMESTART 0.{x:06d}\n' for x in (18400, 35000, 51600, 84800))
        rows = [dict(signal=t) for t in (10000, 26600, 43200, 76400)]
        self.assertEqual(compare_clock(raw, rows)['offset_us'], 8400)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            compare_clock(raw, rows[:2])

    def test_commit_fit_requires_independent_scan_evidence(self):
        from tools.graphics.present.fence_check import commit_clock, compare_clock
        raw = ''.join(f'DECON_FRAMESTART 0.{x:06d}\n' for x in (1800, 18400, 35000, 51600, 68200, 84800))
        raw += ''.join(f'ATOMIC_FLUSH 0.{x:06d}\n' for x in (16500, 33000, 50000, 82000))
        rows = [dict(signal=t) for t in (10000, 26600, 43200, 76400)]
        with self.assertRaises(ValueError):
            compare_clock(raw, rows)
        with self.assertRaisesRegex(ValueError, 'unconfirmed'):
            commit_clock(raw, rows)
        raw += 'DONE_US 0.073200\n'
        fit = commit_clock(raw, rows)
        self.assertEqual(fit['extra_scans_us'], [68200])
        self.assertEqual(fit['offset_us'], 8400)
        for invalid in (raw+'ATOMIC_FLUSH 0.066000\n', raw+'ATOMIC_FLUSH 0.030000\n',
                        raw+'DONE_US 0.073300\n'):
            with self.assertRaises(ValueError):
                commit_clock(invalid, rows)

    def test_slow_request_belongs_to_previous_slot_owner(self):
        from tools.graphics.present.fence_check import reuse_waits
        previous = dict(frame=120, seq=7, acquire=200, release_time=50000, flush_time=500,
                        flush_to_acquire=500, consumer_tid=12, release_tid=13)
        current = dict(frame=124, seq=7, acquire=25000, release_in_request=True, request_time=26000,
                       delay_to_release=24000, release_tid=14)
        row, = reuse_waits([previous, current])
        self.assertEqual((row['releaser'], row['consumed_before_request_us']), (13, 25000))
        for bad in [dict(seq=8), dict(release_time=49999), dict(flush_to_acquire=None)]:
            with self.assertRaises(ValueError):
                reuse_waits([{**previous, **bad}, current])


class RendererScheduleTest(unittest.TestCase):
    def test_partition_preemption_sleep_and_racing_wake(self):
        from tools.graphics.present.render_sched import parse, split
        raw = """RSCHED 8 12
RCOUNT 7 7
RSW 100 0 R 12
RWK 105 12
RSW 110 12 R+ 7
RSW 130 7 R 12
RSW 150 12 S 7
RWK 180 12
RSW 190 7 R 12"""
        trace = parse(raw, 8)
        self.assertEqual(split(trace, 105, 183), dict(run=25, ready=23, sleep=30))
        for start, end in [(99, 120), (120, 191), (120, 120)]:
            with self.assertRaises(ValueError):
                split(trace, start, end)
        for invalid in [raw.replace('7 7', '7 8'), raw.replace('180', '120'),
                        raw.replace('12 S', '12 X'), raw.replace('RWK 180 12', 'RWK 180 8'),
                        raw.replace('RWK 180 12', '').replace('7 7', '6 6')]:
            with self.assertRaises(ValueError):
                parse(invalid, 8)


class RendererProfileTest(unittest.TestCase):
    def test_only_count_matching_pc_and_caller_in_window(self):
        from tools.graphics.present.render_profile import samples
        raw = """RPROFILE 8 12
RPC 50 ld-musl-aarch64.so.1 9d930 libskia_canvaskit.z.so 2b4280
RPC 101 ld-musl-aarch64.so.1 9d930 libskia_canvaskit.z.so 2b4280
RPC 102 ld-musl-aarch64.so.1 9d918 libskia_canvaskit.z.so 403a0c
RPC 103 ld-musl-aarch64.so.1 9d9fc libskia_canvaskit.z.so 403a0c
RPC 104 ld-musl-aarch64.so.1 9d918 other.so 403a0c
RPC 150 unknown 0 unknown 0
RPROFILE_END
DevPace: window=100,110"""
        self.assertEqual(samples(raw, 8, 12), dict(upload=1, raster=1, other=1, other_copy=1))
        for bad in [raw.replace('RPROFILE_END', ''), raw.replace('150', '109'), raw.replace('8 12','8 13')]:
            with self.assertRaises(ValueError):
                samples(bad, 8, 12)
