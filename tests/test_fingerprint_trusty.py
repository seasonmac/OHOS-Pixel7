import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from zipfile import ZipFile

from tools.fingerprint import cp3a_inputs as stock, sg_check, trusty_stage


def boot_image(text):
    data = bytearray(256 + len(text))
    struct.pack_into('<4sIII', data, 0, b'FBPK', 2, 112, 104)
    data[32:32+len(stock.LOADER)] = stock.LOADER.encode()
    struct.pack_into('<II', data, 104, 1, len(data))
    data[116:120] = b'tzsw'
    struct.pack_into('<QQ', data, 192, 256, len(text))
    data[256:] = text
    return data


class TrustedInputs(unittest.TestCase):
    info = ('require version-bootloader='+stock.LOADER).encode()

    def test_tzsw_range(self):
        payload = stock.TEE.encode()
        boot = boot_image(payload)
        report = stock.verify_boot(boot, self.info)
        self.assertEqual(report['tzsw_sha256'], hashlib.sha256(payload).hexdigest())
        with self.assertRaises(ValueError):
            stock.verify_boot(boot, self.info.replace(b'15902555', b'15199429'))
        with self.assertRaises(ValueError):
            stock.verify_boot(boot_image(payload.replace(b'15729144', b'15179829')), self.info)
        with self.assertRaises(ValueError):
            stock.verify_boot(boot[:-1], self.info)
        struct.pack_into('<Q', boot, 200, 4)
        with self.assertRaises(ValueError):
            stock.verify_boot(boot, self.info)

    def test_untrusted_inputs_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            bad = tmp/'bad.zip'
            dest = tmp/'dest'
            with ZipFile(bad, 'w') as z:
                z.writestr('SHA256SUMS', b'')
            with self.assertRaisesRegex(ValueError, 'factory hash'):
                stock.collect(bad, dest)
            with self.assertRaisesRegex(ValueError, 'manifest'):
                trusty_stage.stage(bad, dest)
            with self.assertRaisesRegex(ValueError, 'vendor_kernel_boot'):
                sg_check.verify(bad, bad)
            self.assertFalse(dest.exists())

    def test_no_trusted_storage_data_staged(self):
        self.assertEqual(len(trusty_stage.STAGE), 6)
        self.assertFalse(any(path.endswith('.app') for path in trusty_stage.STAGE))
        with self.assertRaises(ValueError):
            stock.resolve(Path('.'), '../libtrusty.so')
