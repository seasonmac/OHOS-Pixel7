import io
import unittest
from zipfile import ZipFile

from tools.fingerprint.fth_extract import extract


class StockInput(unittest.TestCase):
    def test_unexpected_dlkm_rejected_before_extraction(self):
        output = io.BytesIO()
        for payload in (b'', b'\x00'*58109952):
            inner = io.BytesIO()
            with ZipFile(inner, 'w', compression=8) as z:
                z.writestr('vendor_dlkm.img', payload)
            outer = io.BytesIO()
            with ZipFile(outer, 'w') as z:
                z.writestr('panther-cp2a.260705.006/image-panther-cp2a.260705.006.zip', inner.getvalue())
            with self.assertRaisesRegex(ValueError, 'unexpected vendor_dlkm'):
                extract(outer, output)
            self.assertEqual(output.getvalue(), b'')
