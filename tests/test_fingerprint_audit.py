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

    def test_stock_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'etc').mkdir()
            files = ('firmware/g7.app', 'lib64/libgf_hal.so', 'lib64/fp_utils.so',
                     'lib64/biometricsuez.so', 'bin/trusty_apploader', 'bin/storageproxyd')
            for name in files:
                (root/name).parent.mkdir(exist_ok=True)
                (root/name).write_bytes(b'')
            (root/'firmware/other.app').write_bytes(b'')
            report = vendor_files(root)
            self.assertEqual(set(report), set(files))
            self.assertEqual(report['firmware/g7.app']['sha256'],
                             'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855')
