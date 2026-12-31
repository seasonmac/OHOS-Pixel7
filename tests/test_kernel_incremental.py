from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import kernel_incremental as ki


class KernelIncrementalTest(unittest.TestCase):
    def test_only_append_installs_rule(self):
        for end in (b'', b'\n'):
            old = b'/dev/access_token_id 0666 3020 3020' + end
            new = ki.with_node(old)
            self.assertTrue(new.startswith(old))
            self.assertEqual(new.splitlines(), old.splitlines() + [b'/dev/code_sign 0660 0 3060'])
            with self.assertRaises(ValueError):
                ki.with_node(new)
        for old in (b'', b'/dev/access_token_id ' + b'x' * 4096):
            with self.assertRaises(ValueError):
                ki.with_node(old)

    def test_refuse_nonzero_hole_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp)/'vendor.img'
            img.write_bytes(b'preserve')
            module = Path(tmp)/'rfkill.ko'
            data = bytearray(431873)
            data[84 * 4096] = 1
            module.write_bytes(data)
            with patch.object(ki, 'tool', return_value=b'original'), patch.object(
                    ki, 'OLD_MODULE', ki.SHA(b'original').hexdigest()):
                with self.assertRaisesRegex(ValueError, 'sparse inode'):
                    ki.replace_module(img, module)
            self.assertEqual(img.read_bytes(), b'preserve')
