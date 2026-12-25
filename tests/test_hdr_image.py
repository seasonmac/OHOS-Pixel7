from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import hdr_incremental as hdr


class HdrImageTest(unittest.TestCase):
    def test_only_surface_and_swapchain_on_linear(self):
        with patch.object(hdr, 'require_hash') as check, patch.object(hdr, 'assemble') as assemble:
            hdr.build('linear', 'lp', 'artifacts', Path('candidate'), 'out')
        args, kwargs = assemble.call_args
        self.assertEqual(args[:5], ('linear', 'lp', 'artifacts', 'out', hdr.LINEAR))
        self.assertEqual(args[6], 'hdr.json')
        self.assertEqual(set(kwargs['extra_modules']), set(hdr.CAMERA) | set(hdr.COMBINED))
        self.assertEqual([(path, label) for path, _, label in args[5]], [
            ('/system/lib64/chipset-sdk-sp/libsurface.z.so', 'system_lib_file'),
            ('/system/lib64/libvulkan_swapchain.so', 'system_lib_file')])
        self.assertEqual(check.call_count, 2)
        for _, transform, _ in args[5]:
            with self.assertRaisesRegex(ValueError, 'unexpected control'):
                transform(b'unexpected base')

    def test_mismatched_pair_never_assembled(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hdr, 'assemble') as assemble:
            root = Path(tmp)
            for lib in hdr.LIBS:
                (root / Path(lib).name).write_bytes(b'bad')
            with self.assertRaises(ValueError):
                hdr.build('linear', 'lp', 'artifacts', root, 'out')
            assemble.assert_not_called()
