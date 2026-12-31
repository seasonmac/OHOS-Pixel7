from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import linear_incremental as linear
import phone_p0


class LinearImageTest(unittest.TestCase):
    def test_icd_added_once_then_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / linear.ICD[1:]
            lib.parent.mkdir(parents=True)
            lib.write_bytes(b'test')
            entries = {linear.ICD: dict(sha256=phone_p0.digest(lib), mode='0o100644',
                                        uid=0, gid=0, label='u:object_r:system_lib_file:s0')}
            with patch.object(phone_p0, 'debug') as debug, patch('phone_p0.subprocess.run'):
                phone_p0.install(root/'system.img', 'system', root, entries, additions=phone_p0.NEW)
                self.assertEqual(debug.call_args.args[1][0], 'write file0 '+linear.ICD)
                phone_p0.install(root/'system.img', 'system', root, entries, additions=set())
                self.assertEqual(debug.call_args.args[1][:2],
                                 ['rm '+linear.ICD, 'write file0 '+linear.ICD])

    def test_only_paired_graphics_replacements(self):
        icd, alloc = Path('icd.so'), Path('alloc.so')
        with patch.object(linear, 'require_hash') as check, patch.object(linear, 'assemble') as assemble:
            linear.build('bus', 'lp', 'kernel', icd, alloc, 'dest')
        self.assertEqual(check.call_args_list, [call(icd, linear.ICD_TRIAL), call(alloc, linear.ALLOC_TRIAL)])
        args, opts = assemble.call_args
        self.assertEqual(args[:5], ('bus', 'lp', 'kernel', 'dest', linear.BUS))
        self.assertEqual(args[6], 'linear.json')
        self.assertEqual(set(opts['extra_modules']), set(linear.CAMERA) | set(linear.COMBINED))
        self.assertEqual([(path, label) for path, _, label in args[5]], [
            ('/system/lib64/libpanther_icd.so', 'system_lib_file'),
            ('/vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so', 'vendor_lib_file')])
        for _, transform, _ in args[5]:
            with self.assertRaisesRegex(ValueError, 'unexpected control'):
                transform(b'wrong installed library')

    def test_wrong_allocator_rejected_before_packaging(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(linear, 'assemble') as assemble:
            lib = Path(tmp)/'icd.so'
            lib.write_bytes(b'test')
            with patch.object(linear, 'ICD_TRIAL', phone_p0.digest(lib)):
                with self.assertRaisesRegex(ValueError, 'Unexpected input'):
                    linear.build('bus', 'lp', 'kernel', lib, lib, 'dest')
            assemble.assert_not_called()
