"""Exercise the parser using an existing private HWL log, never a fake profile."""
import os
from pathlib import Path
import unittest

if __package__:
    from .extract import extract
else:
    from extract import extract


class Capture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = Path(os.environ.get('HWL_LOG', 'out/trio2/jan13.log'))
        if not src.is_file():
            raise unittest.SkipTest('set HWL_LOG to the private CP2A metadata capture')
        cls.log = src.read_text()

    def test_only_static_rows(self):
        lines = extract(self.log).splitlines()
        headers = [list(map(int, line.split())) for line in lines if len(line.split()) == 8]
        self.assertEqual([r[0] for r in headers], [0, 1])
        self.assertEqual({r[1] for r in headers}, {0, 1})
        self.assertEqual(len(lines), sum(r[-1] for r in headers) + 2)
        for line in lines:
            self.assertIn(len(line.split()), (3, 8))
            self.assertRegex(line, r'^-?\d+(?: -?\d+)+$')

    def test_session_capture(self):
        session = Path(os.environ.get('HWL_SESSION_LOG', 'out/trio2/jan16.log'))
        if not session.is_file():
            self.skipTest('set HWL_SESSION_LOG to the matching idle session capture')
        log = session.read_text()
        self.assertIn('hwl session released id=1', log)
        self.assertEqual(extract(log), extract(self.log))
        for marker in ('hwl session begin id=0', 'hwl session id=1 rc=0 valid=1',
                       'hwl session released id=1'):
            with self.assertRaises(ValueError):
                extract(log.replace(marker, '', 1))

    def test_reject_incomplete_or_ambiguous(self):
        output = next(line for line in self.log.splitlines() if line.startswith('hwl output '))
        for broken in (self.log + self.log, self.log.replace(output, '', 1),
                       self.log.replace('hwl exit=0', 'hwl exit=1'),
                       self.log.replace('facing=1', 'facing=0'),
                       self.log.replace('hwl tags id=1 rc=0', 'hwl tags id=1 rc=1')):
            with self.assertRaises(ValueError):
                extract(broken)


if __name__ == '__main__':
    unittest.main()
