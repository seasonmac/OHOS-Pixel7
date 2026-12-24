from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import rs_incremental as rs


class IncrementalTest(unittest.TestCase):
    def test_only_service_content_can_change(self):
        attrs = (0o644, 0, 0, ('security.selinux',))
        before = {rs.RS: ('file', rs.BEFORE, *attrs), 'other': ('dir', None)}
        after = dict(before)
        after[rs.RS] = ('file', rs.AFTER, *attrs)
        rs.compare(before, after)
        for bad in [before, {}, dict(after, extra=()), dict(after, other=('file', '')),
                    {**after, rs.RS: ('file', rs.AFTER, 0o644, 0, 0, ())}]:
            with self.assertRaises(ValueError):
                rs.compare(before, bad)

    def test_missing_or_wrong_image_does_not_publish(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dest = root/'images'
            lib = root/'test.so'
            lib.write_bytes(b'incorrect')
            with self.assertRaises(ValueError):
                rs.build(root, lib, dest)
            self.assertFalse(dest.exists())
