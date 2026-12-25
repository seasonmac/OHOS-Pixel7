import struct
import unittest

from tools.boot.compare_kernel import build_id, kernel_id, unpack


class KernelNotes(unittest.TestCase):
    def test_main_image_excludes_vdso(self):
        prefix = bytes.fromhex('0600000001000000000100004c696e757800000000000000'
                               '0600000004000000010100004c696e757800000000000000')
        gnu = struct.pack('<III4s', 4, 20, 3, b'GNU')
        main = prefix + gnu + bytes(range(20))
        vdso = gnu + bytes(20)
        self.assertEqual(kernel_id(vdso + main + vdso), bytes(range(20)).hex())
        self.assertEqual(build_id(main), kernel_id(main))
        for bad in (main[:-1], main + main, vdso, b''):
            with self.assertRaises(ValueError):
                kernel_id(bad)
        for bad in (main[:-1], main + vdso, b'', main + b'X'):
            with self.assertRaises(ValueError):
                build_id(bad)

    def test_wrong_boot_headers(self):
        for data in (b'', bytes(4096), b'ANDROID!' + bytes(4088)):
            with self.assertRaises(ValueError):
                unpack(data)
