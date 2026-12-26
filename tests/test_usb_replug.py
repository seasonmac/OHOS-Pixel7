"""Host tests for the Pixel USB policy and the single-script image change."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.power import usb_super as usb


class UsbReplug(unittest.TestCase):
    def test_runtime_pm(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policies = {'11200000.phy': 'on', '11210000.usb': 'auto', '11210000.dwc3': 'auto'}
            for dev in policies:
                folder = root/dev/'power'
                folder.mkdir(parents=True)
                (folder/'control').write_text('on')
            script = usb.SCRIPT.read_text().replace('/sys/bus/platform/devices', tmp)
            subprocess.run(['sh', '-eu'], input=script, text=True, check=True)
            for dev, policy in policies.items():
                self.assertEqual((root/dev/'power/control').read_text().strip(), policy)

    def test_only_payload_may_change(self):
        old = ('file', usb.STOCK, 0o644, 0, 0, ())
        sha = usb.image.digest(usb.SCRIPT)
        updated = ('file', sha, *old[2:])
        base = {usb.PATH: old}
        usb.compare(base, {usb.PATH: updated}, sha)
        for bad in [base, {usb.PATH: updated, '/vendor/extra': updated},
                    {usb.PATH: (*updated[:-1], ('security.selinux',))},
                    {usb.PATH: ('file', sha, 0o755, 0, 0, ())}]:
            with self.assertRaises(ValueError):
                usb.compare(base, bad, sha)
