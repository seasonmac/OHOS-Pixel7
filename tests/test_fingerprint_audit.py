import tempfile
import unittest
from pathlib import Path

from tools.fingerprint.audit import SERVICE, inspect_elf, registered, vendor_files


def table(name):
    return f"""device0 :0x4000201 :{SERVICE}
hdf service information in user space, format:
serviceName :devClass :devId
{name} :0x100 :0x2000101
total 1 services in user space
"""


class FingerprintAudit(unittest.TestCase):
    def test_registration(self):
        self.assertTrue(registered(table(SERVICE)))
        self.assertFalse(registered(table('pin_auth_interface_service')))
        self.assertFalse(registered(table(SERVICE+'_test')))

    def test_corrupt_table(self):
        for dump in ('', table(SERVICE).split('total')[0], table(SERVICE).replace('total 1', 'total 2')):
            with self.assertRaises(ValueError):
                registered(dump)

    def test_vendor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                vendor_files(root)
            (root/'etc/init').mkdir(parents=True)
            (root/'lib64').mkdir()
            f = root/'etc/init/goodix.rc'
            f.write_text('')
            (root/'lib64/libtrusty.so').symlink_to(f)
            (root/'etc/init/camera.rc').write_text('')
            self.assertEqual(vendor_files(root), {'etc/init/goodix.rc': {'inspected': False}})
            with self.assertRaises(ValueError):
                inspect_elf(f)
