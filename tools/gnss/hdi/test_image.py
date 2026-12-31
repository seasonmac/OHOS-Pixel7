from pathlib import Path
import unittest

if __package__:
    from . import image
else:
    import image


class RegistrationImage(unittest.TestCase):
    def test_changes_are_exact(self):
        after = {p: ('file', h, 0o644, 0, 0, ('u:object_r:vendor_' +
                 ('lib_file' if p == image.ADAPTER else 'etc_file') + ':s0',))
                 for p,h in image.PAYLOAD.items()}
        after['/vendor/lib64/other.so'] = ('file', 'unchanged', 0o644, 0, 0, ())
        before = {p: (row[0], 'old', *row[2:]) if p in image.PAYLOAD else row
                  for p,row in after.items() if p != image.ADAPTER}
        image.compare(before, after)
        for key, changed in [(image.ADAPTER, ('file', 'wrong', 0o644, 0, 0, ())),
                             ('/vendor/lib64/other.so', ('link', 'changed')),
                             ('/vendor/system_ext', ('dir', None))]:
            with self.assertRaises(ValueError):
                image.compare(before, {**after, key: changed})
        with self.assertRaises(ValueError):
            image.compare(before, {k:v for k,v in after.items() if k != image.ADAPTER})
        with self.assertRaises(ValueError):
            image.compare(before, {k:v for k,v in after.items() if k in image.PAYLOAD})

    def test_pins(self):
        self.assertEqual(set(image.INPUT), {'lp.bin', 'super.img', 'system.img', 'vendor.img',
                                           'system_dlkm.img', 'vendor_dlkm.img'})
        self.assertEqual({Path(p).name for p in image.PAYLOAD},
                         {'hdf_default.hcb', 'hdf_devhost.cfg', 'vendorGnssAdapter.so'})


if __name__ == '__main__':
    unittest.main()
