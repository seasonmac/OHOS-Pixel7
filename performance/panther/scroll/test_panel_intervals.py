import unittest
from panel_intervals import parse, summarize


def sample(seq, lo, hi, ids):
    events = ''.join(f'< 1.{i:06d}> DECON_FRAMEDONE\n' for i in ids)
    return f'SAMPLE {seq} {lo}\n{events}END {seq} {hi}\n'


class PanelTest(unittest.TestCase):
    def test_excludes_history_and_deduplicates(self):
        raw = sample(1, 20, 21, [1, 2, 3]) + sample(2, 23, 23, [2, 3, 4, 5])
        self.assertEqual(parse(raw+'COMPLETE\n'), [1000003, 1000004, 1000005])

    def test_bad_traces(self):
        first = sample(1, 2, 2, [1, 2])
        for bad in [sample(2, 4, 4, [3, 4]), sample(2, 4, 4, [2, 3]),
                    sample(2, 3, 3, [1, 3]), sample(2, 1, 3, [2, 3]),
                    sample(2, 3, 3, [2, 3, 3]), sample(3, 3, 3, [2, 3])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(first+bad+'COMPLETE')
        with self.assertRaises(ValueError):
            parse(first+sample(2, 3, 3, [2, 3]))
        with self.assertRaises(ValueError):
            parse(sample(1, 1, 2, [1, 2])+sample(2, 2, 3, [2, 3])+'COMPLETE')

    def test_threshold_and_rank(self):
        times = [0]
        for gap in [16667]*37 + [25000, 25001, 50000]:
            times.append(times[-1]+gap)
        stats = summarize(times, 60)
        self.assertEqual(stats['p95_ms'], 25)
        self.assertEqual(stats['long_percent'], 5)
        self.assertEqual(summarize(times, 90)['long_intervals'], 40)
        with self.assertRaises(ValueError):
            summarize(times[:20], 60)

    def test_stalled_tail(self):
        raw = sample(1, 10, 10, [10]) + sample(2, 49, 49, range(10, 50))
        raw += sample(3, 49, 49, range(10, 50))
        with self.assertRaisesRegex(ValueError, 'stall'):
            parse(raw+'COMPLETE')

    def test_te_threshold(self):
        from panel_intervals import analyze
        raw = ''
        for i in range(1, 22):
            raw += f'TE {i} {i * 0.2:.2f} {12 * i}\n'
            raw += sample(i, 2*i, 2*i, range(2*i-2, 2*i+1))
        raw += 'COMPLETE'
        self.assertEqual(analyze(raw, 60)['long_percent'], 0)
        self.assertEqual(analyze(raw, 90)['te_hz'], 60)
        self.assertIsNone(analyze(raw, 90)['long_percent'])
        legacy = '\n'.join(s for s in raw.splitlines() if not s.startswith('TE '))
        self.assertIsNone(analyze(legacy, 60)['long_percent'])
        with self.assertRaises(ValueError):
            analyze(raw.replace('TE 2 ', 'TE 1 '), 60)

    def test_torn_ring_needs_complete_independent_overlap(self):
        head = sample(1, 4, 4, [1, 2, 3, 4])
        tail = sample(3, 8, 8, [4, 5, 6, 7, 8])
        def trace(ids, end=tail):
            return head + sample(2, 5, 7, ids) + end + 'COMPLETE'
        self.assertEqual(parse(trace([7, 3, 4, 5])), list(range(1000005, 1000009)))
        for ids in ([9, 3, 4, 5], [7, 3, 5], [7, 3, 4, 3], [7, 3, 4, 7]):
            with self.assertRaises(ValueError):
                parse(trace(ids))
        with self.assertRaises(ValueError):
            parse(trace([7, 3, 4, 5], ''))
