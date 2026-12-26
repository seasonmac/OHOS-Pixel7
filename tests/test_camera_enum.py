"""No device access. Test the artifact checks used by HWL_ENUM_ONLY=1."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.camera.vdi.check_enum import verify, verify_stubs


class EnumOnlyTest(unittest.TestCase):
    def test_dependencies_and_markers(self):
        symbols = ('1: 0000 4 OBJECT GLOBAL DEFAULT 21 pantherCameraEnumerationOnly\n'
                   '2: 0004 8 OBJECT GLOBAL DEFAULT 21 hdfVdiDesc\n'
                   '3: 0000 0 FUNC GLOBAL DEFAULT UND lstat')
        libs = ''.join(f'(NEEDED) Shared library: [{name}]\n' for name in
                       ('libmetadata.z.so', 'libc++.so', 'libutils.z.so', 'libc.so'))
        verify(symbols, libs)
        for name in ('pantherCameraEnumerationOnly', 'hdfVdiDesc'):
            with self.assertRaises(ValueError):
                verify(symbols.replace(name, 'other'), libs)
        for name in ('send', 'recv', 'ioctl', 'open', 'poll', 'pthread_create'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify(symbols.replace('lstat', name), libs)
        with self.assertRaises(ValueError):
            verify(symbols, libs + '(NEEDED) Shared library: [libsurface.z.so]')

    def test_no_worker_or_device_calls(self):
        code = ''.join(f'0000 <ns::Host::{method}()>:\n    0: mov w0, {value}\n    4: ret\n\n'
                       for method, value in [('OpenCamera', '#-4'), ('SetFlashlight', '#-4'),
                                             ('CloseAllCameras', 'wzr')])
        verify_stubs(code)
        for invalid in [code + code, code.replace('#-4', 'wzr', 1),
                        code.replace('0: mov', '0: bl worker\n  4: mov'),
                        code.replace('CloseAllCameras', 'Other')]:
            with self.assertRaises(ValueError):
                verify_stubs(invalid)

    def test_conflicting_build_flags_fail_before_build(self):
        build = Path(__file__).resolve().parents[1] / 'tools/camera/vdi/build.sh'
        with tempfile.TemporaryDirectory() as root:
            result = subprocess.run(['bash', build, 'unused', root], capture_output=True,
                                    env=dict(os.environ, HWL_ENUM_ONLY='1', HWL_PREVIEW='1'))
            self.assertEqual(result.returncode, 2)
            self.assertIn(b'cannot enable preview', result.stderr)
            self.assertFalse(list(Path(root).iterdir()))
