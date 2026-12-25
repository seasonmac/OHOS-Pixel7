"""Regression checks for the device trace filter and HAP/RS time joins."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.graphics.present.queue_check import Span, align, correlate, parse_spans, phase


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
        phase(rows, 'DONE_US 0.000050\nDONE_US 0.000061\n')
        self.assertEqual(rows[0]['since_done'], 3)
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
