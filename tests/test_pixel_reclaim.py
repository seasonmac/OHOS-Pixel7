"""Offline replay of the observed prev->next overwrite. No device access."""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import phone162 as phone
import pixel_reclaim as px


class LayoutTest(unittest.TestCase):
    def test_panic_addresses(self):
        self.assertEqual(0xffffff8003209ea8 - 0xffffff80032092c0, px.NODE)
        self.assertEqual(0xffffff800895d6e8 - 0xffffff800895cb00, px.NODE)
        initial = (-300*250) & 0xffffffff
        self.assertAlmostEqual((0x1000ec6a3 - initial)/250, 4173.420)

    def test_unknown_input(self):
        with self.assertRaisesRegex(ValueError, 'unknown pixel_stat_mm'):
            px.adapt(b'', b'')

    @unittest.skipUnless((ROOT/'.build/inputs/phone162/init_boot.img').is_file(),
                         'requires private panther baseline')
    def test_reclaim_while_queued(self):
        path = ROOT/'.build/inputs/phone162/init_boot.img'
        cpio = phone.READER['ramdisk'](path)
        orig = dict(phone.READER['modules'](cpio))
        fixed = dict(phone.READER['modules'](px.ramdisk(phone.READER, cpio)))
        self.assertEqual([n for n in orig if orig[n] != fixed[n]], ['pixel_stat_mm.ko'])
        a, b = (v['pixel_stat_mm.ko'] for v in (orig, fixed))
        self.assertEqual(phone.versions(a), phone.versions(b))
        self.assertEqual(phone.SHA(b).hexdigest(),
                         '4b4ef142e7181c5885aa359da55100ed605fd2f4816f4bfd7c447f1cc0438fce')
        with self.assertRaisesRegex(ValueError, 'unsafe direct reclaim'):
            px.verify_layout(orig['vh_sched.ko'], a)
        with self.assertRaisesRegex(ValueError, 'unknown vh_sched'):
            px.adapt(b'', a)
        for module, safe in [(a, False), (b, True)]:
            # Use the actual scaled offsets decoded from both AArch64 instructions.
            store, load = px.offsets(module)
            task = bytearray(px.NODE+16)
            expected = 0xffffff8003209ea8
            ticks = 0x1000ec6a3
            struct.pack_into('<Q', task, px.NODE, expected)
            struct.pack_into('<Q', task, store, ticks)
            self.assertEqual(struct.unpack_from('<Q', task, load)[0], ticks)
            self.assertEqual(struct.unpack_from('<Q', task, px.NODE)[0],
                             expected if safe else ticks)


if __name__ == '__main__':
    unittest.main()
