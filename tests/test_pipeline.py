import gzip
import importlib.util
from pathlib import Path
import stat
import struct
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("verify", ROOT/"scripts/verify-images.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def entry(name, payload=b""):
    fields = [1, stat.S_IFREG | 0o644, 0, 0, 1, 0, len(payload),
              0, 0, 0, 0, len(name)+1, 0]
    data = b"070701" + "".join(f"{v:08x}" for v in fields).encode() + name + b"\0"
    return data + bytes(-len(data) % 4) + payload + bytes(-len(payload) % 4)


class Pipeline(unittest.TestCase):
    def test_vendor_v4_header_and_module_filter(self):
        disk = gzip.compress(entry(b"lib/modules/mod.ko", b"abc") +
                             entry(b"other.txt", b"data") + entry(b"TRAILER!!!"))
        header = bytearray(4096)
        struct.pack_into("<8sII", header, 0, b"VNDRBOOT", 4, 2048)
        struct.pack_into("<I", header, 24, len(disk))
        struct.pack_into("<I", header, 2096, 2128)
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp)/"vendor_kernel_boot.img"
            img.write_bytes(header+disk)
            self.assertEqual(dict(verify.reader.modules(verify.reader.ramdisk(img))), {"mod.ko": b"abc"})
            img.write_bytes(header+disk[:-1])
            with self.assertRaises(ValueError):
                verify.reader.ramdisk(img)

    def test_malformed_archive(self):
        with self.assertRaises(ValueError):
            list(verify.reader.modules(entry(b"test.ko", b"content")[:-3]))

    def test_super_must_contain_all_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            raw = folder/"super.raw"
            geo = {}
            contents = b""
            for i, name in enumerate(("system", "vendor", "system_dlkm", "vendor_dlkm")):
                data = bytes([i+1])*512
                contents += data
                (folder/(name+".img")).write_bytes(data)
                geo[name+"_a"] = {"extents": [{"offset": i, "length": 1}]}
            raw.write_bytes(contents)
            verify.check_super(raw, {"geometry": geo}, folder)
            for wrong in (contents[:-1], contents[:-1]+b"X"):
                raw.write_bytes(wrong)
                with self.assertRaises(SystemExit):
                    verify.check_super(raw, {"geometry": geo}, folder)


if __name__ == "__main__":
    unittest.main()
