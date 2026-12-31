from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools.power.wake_pair import ICU, PRESERVE, WAKE, check_files


class WakePair(unittest.TestCase):
    def test_deltas(self):
        for change in (WAKE, PRESERVE):
            attrs = (0o644, 0, 0, ('system_lib_file',))
            before = {change.path: ('file', change.stock, *attrs)}
            after = {change.path: ('file', change.candidate, *attrs)}
            change.compare(before, after)
            for invalid in (before, {}, {**after, '/system/bin/extra': ()},
                            {change.path: ('file', change.candidate, 0o755, 0, 0, attrs[-1])},
                            {change.path: ('file', change.candidate, *attrs[:-1], ())}):
                with self.assertRaises(ValueError):
                    change.compare(before, invalid)

    def test_inventory(self):
        files = {f'/system/{i}': ('file', 'a'*64) for i in range(4556)}
        files[PRESERVE.path] = ('file', PRESERVE.candidate)
        files[ICU] = ('file', '9972f926a86e7081502a9c5ff1cc14f6bd8088657dab4d5b59366a64e535f620')
        lines = [f'{v[1]}  {k}' for k, v in files.items() if k != ICU]
        lines.extend(['49ffcff1815988587c276d7daab7c44642f747bd6413592a01e4f679cb76d9de  '+ICU, 'END'])
        with TemporaryDirectory() as d:
            path = Path(d)/'inventory'
            path.write_text('\n'.join(lines))
            check_files(files, path)
            for invalid in (lines[:-1], [lines[1], *lines[1:]], ['x', *lines[1:]]):
                path.write_text('\n'.join(invalid))
                with self.assertRaises(ValueError):
                    check_files(files, path)
