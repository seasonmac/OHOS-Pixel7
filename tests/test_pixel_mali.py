"""Regression tests for the pinned 6.1.162 CSF loader."""
import os
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import phone162
import pixel_mali
from pixel_reclaim import sections

INPUT = Path(os.getenv('PANTHER_TEST_INPUTS', ROOT/'.build/inputs/phone162'))


class MaliTest(unittest.TestCase):
    def test_unknown_module(self):
        with self.assertRaisesRegex(ValueError, 'unknown panther'):
            pixel_mali.adapt(b'')

    @unittest.skipUnless((INPUT/'vendor.img').is_file(), 'requires private vendor image')
    def test_small_pages(self):
        old = phone162.tool('debugfs', '-R', 'cat /modules/mali_kbase.ko', INPUT/'vendor.img')
        new = pixel_mali.adapt(old)
        self.assertEqual(phone162.SHA(new).hexdigest(), pixel_mali.FIXED)
        self.assertEqual(phone162.versions(new), phone162.versions(old))
        text = sections(old)[b'.text'][0]
        site = text + pixel_mali.SITE
        self.assertEqual(old[:site], new[:site])
        self.assertEqual(old[site+4:], new[site+4:])
        instruction, = struct.unpack_from('<I', new, site)
        self.assertEqual(instruction & 0xff00001f, 0x54000000)
        self.assertEqual(pixel_mali.SITE + ((instruction >> 5) & 0x7ffff)*4, 0x9f838)
        with self.assertRaises(ValueError):
            pixel_mali.adapt(new)

    @unittest.skipUnless((INPUT/'system.img').is_file(), 'requires private system image')
    def test_system(self):
        files = phone162.read_hashes(ROOT/'baselines/phone162-system.sha256')
        self.assertEqual(len(files), 11)
        for path, expected in files.items():
            with self.subTest(path=path):
                data = phone162.tool('debugfs', '-R', 'cat '+path, INPUT/'system.img')
                self.assertEqual(phone162.SHA(data).hexdigest(), expected)


if __name__ == '__main__':
    unittest.main()
