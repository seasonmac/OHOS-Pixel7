from pathlib import Path
import runpy
import unittest

analyze = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/panther-usf/score.py'))['analyze']


def capture():
    lines = []
    for k in (1, 2, 257, 6):
        lines.extend([f'sensor {k} device', f'activate {k} 0'])
        lines.extend(f'sample {k} {i*50000000} 0.0 {i/100} 9.8' for i in range(1, 16))
        lines.append(f'stop {k} 0 0')
    return '\n'.join(lines)


class SensorValidation(unittest.TestCase):
    def test_all_channels(self):
        result = analyze(capture())
        self.assertEqual(set(result), {1, 2, 257, 6})
        self.assertEqual(result[257][2:], (50.0, 50.0))

    def test_failure_after_success(self):
        for failure in ('activate 1 -5', 'stop 1 -5 0', 'stop 1 0 1', 'sample 1 800000000 1 2 3'):
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                analyze(capture()+'\n'+failure)

    def test_corrupt_trace(self):
        for old, new in [('sensor 1 device', 'sensor 1 sensor_test'), ('activate 2 0', 'activate 2 201'),
                         ('stop 6 0 0', ''), ('stop 6 0 0', 'stop 6 0 01'),
                         ('sample 1 100000000', 'sample 1 50000000'),
                         ('0.0 0.01', 'nan 0.01'), ('9.8', '0.2')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                analyze(capture().replace(old, new))
        with self.assertRaises(ValueError):
            analyze('')
