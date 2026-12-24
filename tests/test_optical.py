import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/panther-usf'))
from score_optical import check

LOG = """activate 5 0
activate 12 0
{series}
sample 12 112 1 5
sample 12 115 1 0
unsubscribe 5 0
unsubscribe 12 0
rc=0
""".format(series="\n".join(f"sample 5 {t} 3 0.83" for t in range(111, 131)))


class OpticalTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check(LOG), {5: (20, 0.83, 0.83), 12: (2, 0, 5)})

    def test_invalid(self):
        for key, value in [('sample 5 112', 'missing 5 112'), ('0.83', 'nan'), ('0.83', '-1'),
                           ('115', '112'), ('112 1', '112 3'), ('111 3', '111 1'),
                           ('activate 12 0', 'activate 12 201'), ('rc=0', 'rc=1'),
                           ('unsubscribe 5 0', 'unsubscribe 5 1')]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check(LOG.replace(key, value))
