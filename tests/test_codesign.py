import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from kernel.check_codesign import abi_checks, replace, verity_checks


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

    @unittest.skipUnless(shutil.which("c++"), "requires a C++ compiler")
    def test_reject_swapped_offsets_even_when_command_and_size_match(self):
        source = """
#define FS_IOC_ENABLE_CODE_SIGN 0x408066c8
struct code_sign_enable_arg {
    unsigned version, hash_algorithm, block_size, salt_size;
    unsigned long long salt_ptr;
    unsigned sig_size, reserved;
    unsigned long long sig_ptr, padding[7], tree_offset, root_hash_ptr, data_size;
    unsigned flags, cs_version;
};
""" + verity_checks()

        def compile_layout(text):
            return subprocess.run(["c++", "-std=c++17", "-fsyntax-only", "-x", "c++", "-"],
                                  input=text, text=True, capture_output=True)

        good = compile_layout(source)
        self.assertEqual(good.returncode, 0, good.stderr)
        bad = compile_layout(source.replace("tree_offset, root_hash_ptr", "root_hash_ptr, tree_offset"))
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("verity ABI", bad.stderr)
