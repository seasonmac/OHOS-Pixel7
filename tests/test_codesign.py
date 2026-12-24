import tempfile
import unittest
from pathlib import Path

from kernel.check_codesign import abi_checks, replace


class CodeSignProbeTest(unittest.TestCase):
    def test_reject_missing_or_ambiguous_port_anchor(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "source"
            path.write_text("a a")
            for anchor in ("a", "b"):
                with self.assertRaises(ValueError):
                    replace(path, anchor, "modified")
                self.assertEqual(path.read_text(), "a a")

    def test_cert_path_layout_diverges_at_32(self):
        kernel = abi_checks(True)
        app = abi_checks(False)
        self.assertIn("cert_chain_info, __reserved) == 32", kernel)
        self.assertIn("CertPathInfo, app_id) == 32", app)
        for checks in (kernel, app):
            self.assertIn("0x40406b01", checks)
            self.assertIn("0x40406b02", checks)
