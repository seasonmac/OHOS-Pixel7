from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import hevc_incremental as hevc


class HevcImageTest(unittest.TestCase):
    def test_only_replaces_verified_fcodec_and_keeps_bus_drivers(self):
        with patch.object(hevc, 'assemble') as assemble:
            hevc.build('bus', 'lp', 'kernel', Path('candidate.so'), 'new')
        args, options = assemble.call_args
        self.assertEqual(args[:5], ('bus', 'lp', 'kernel', 'new', hevc.BUS))
        self.assertEqual(args[6], 'hevc.json')
        self.assertEqual(len(args[5]), 1)
        path, transform, label = args[5][0]
        self.assertEqual((path, label), ('/system/lib64/libfcodec.z.so', 'system_lib_file'))
        self.assertEqual(set(options['extra_modules']), set(hevc.CAMERA) | set(hevc.COMBINED))
        with self.assertRaisesRegex(ValueError, 'unexpected control'):
            transform(b'unverified')
        with patch.object(Path, 'read_bytes', return_value=b'unverified'):
            with patch('optical_incremental.SHA') as sha:
                sha.return_value.hexdigest.side_effect = [hevc.ORIGINAL, 'different']
                with self.assertRaisesRegex(ValueError, 'unexpected build'):
                    transform(b'control')
