"""The package tests do not invoke the runner or contact a device."""
from pathlib import Path
import io
import subprocess
import tarfile
import tempfile
import unittest

from tools.gnss.package_receiver import BIONIC, OHOS, SRC, closure, normalized


class ReceiverPackageTest(unittest.TestCase):
    def test_abi_boundaries_and_missing_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {name: root/name for name in BIONIC | OHOS}
            for name in ('libc.so', 'linker64'):
                (root/name).write_bytes(b'')
            def needed(path):
                return [] if path.name == 'libc.so' else ['libc.so']
            graph, deps = closure(files, root, needed)
            self.assertEqual(set(deps), {'/vendor/panther/libc.so', '/vendor/panther/linker64'})
            self.assertEqual(set(graph), set(files) | {'libc.so', 'linker64'})
            for bad in ('runner', '../libc.so', 'missing.so'):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    closure(files, root, lambda p: [bad] if p.name == 'gpsd' else needed(p))
            with self.assertRaises(ValueError):
                closure(files, root, lambda p: [] if p.name in OHOS else needed(p))
            del files['libsitril-client.so']
            with self.assertRaises(ValueError):
                closure(files, root, needed)

    def test_archive_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, kind in [('../escape', tarfile.REGTYPE), ('gpsd', tarfile.SYMTYPE)]:
                with tarfile.open(root/'in.tar', 'w') as out:
                    entry = tarfile.TarInfo(name)
                    entry.type = kind
                    out.addfile(entry, io.BytesIO())
                with self.assertRaisesRegex(ValueError, 'invalid session member'):
                    normalized(root/'in.tar', root/'out.tar', root)

    def test_check_only_uses_sibling_files(self):
        # Exercise actual argument and path handling with host-side device
        # prerequisites removed. Stop interpretation before any run logic.
        source = (SRC/'receiver-entry.sh').read_text().split('test "$(id -u)"')[0]
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp)/'receiver'
            script.write_text(source + 'pwd -P\n')
            for args in ([], ['check']):
                result = subprocess.check_output(['sh', script, *args], text=True)
                self.assertEqual(Path(result.strip()), script.parent.resolve())
            for args in (['run', '5'], ['serve'], ['handle', '1000']):
                result = subprocess.run(['sh', script, *args], capture_output=True)
                self.assertEqual((result.returncode, result.stdout), (3, b''))

    def test_board_with_ohos_param_padding(self):
        source = (SRC/'receiver-entry.sh').read_text()
        check = source[source.index('board=$('):source.index('test "$(uname -r)"')]
        for board in ('panther', 'panther ', 'other', 'panther extra'):
            result = subprocess.run(['sh', '-c', 'param() { echo "$board_value"; }\n' + check],
                                    env={'board_value': board})
            self.assertEqual(result.returncode == 0, board.rstrip() == 'panther')

    def test_entry_rejects_invalid_parameters_before_device_checks(self):
        entry = SRC/'receiver-entry.sh'
        subprocess.run(['sh', '-n', entry], check=True)
        for args in [['run'], ['run', '0'], ['run', '61'], ['run', '-1'], ['run', '1', '2'],
                     ['start'], ['check', '1'], ['run', '01'], ['run', '3;echo']]:
            with self.subTest(args=args):
                result = subprocess.run(['sh', entry, *args], capture_output=True)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, b'', b''))
