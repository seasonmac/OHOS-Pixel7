import unittest
from pathlib import Path

from tools.devprobe.cpu_profile import check


def trace():
    source = 'entry/src/main/ets/pages/Index.ets'
    code = (Path('tools/devprobe/app')/source).read_text().splitlines()
    def node(i, name, children):
        line = next(n for n,s in enumerate(code, 1) if 'function '+name+'(' in s)
        return {'id': i, 'callFrame': {'functionName': name, 'url': source, 'lineNumber': line},
                'children': children, 'hitCount': 0}
    return {'tid': 101, 'startTime': 123, 'endTime': 32123,
            'samples': [2]*32, 'timeDeltas': [1000]*32,
            'nodes': [node(1,'profileSlices',[2]),node(2,'profileBatch',[])]}


class CpuProfileTest(unittest.TestCase):
    def test_real_samples_over_hit_count(self):
        self.assertEqual(check(trace(),101)['batch_samples'],32)

    def test_bad_timeline(self):
        for key, value in [('tid',102),('endTime',32122),('samples',[1]*32),
                           ('samples',[3]*32),('timeDeltas',[1000]*31)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(dict(trace(), **{key:value}),101)

    def test_wrong_source_or_stack(self):
        for key, value in [('lineNumber',-1), ('url','Other.ets'), ('functionName','worker')]:
            profile = trace()
            profile['nodes'][1]['callFrame'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(profile,101)
        profile = trace()
        profile['nodes'][0]['children'] = []
        with self.assertRaises(ValueError):
            check(profile,101)
