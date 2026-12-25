import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.gnss import pps_check


class PeripheralProbes(unittest.TestCase):
    def test_compatibility_requires_all_crcs_and_both_digests(self):
        with tempfile.TemporaryDirectory() as directory:
            module = Path(directory)/'module'
            sym = Path(directory)/'Module.symvers'
            module.write_bytes(b'test')
            imports = {f's{i}': i for i in range(17)}
            sym.write_text(''.join(f'0x{i:x} {s}\n' for s, i in imports.items()))
            digest = hashlib.sha256(module.read_bytes()).hexdigest()
            with patch.object(pps_check, 'PPS', digest), patch.object(
                    pps_check, 'KERNEL', hashlib.sha256(sym.read_bytes()).hexdigest()), patch.object(
                    pps_check, 'versions', return_value=imports):
                self.assertEqual(pps_check.check(module, sym), digest)
                imports['s0'] = 1
                with self.assertRaisesRegex(ValueError, 'CRC'):
                    pps_check.check(module, sym)
                imports.pop('s0')
                with self.assertRaisesRegex(ValueError, 'CRC'):
                    pps_check.check(module, sym)
                for path in (module, sym):
                    data = path.read_bytes()
                    path.write_bytes(data+b'x')
                    with self.assertRaisesRegex(ValueError, 'unexpected'):
                        pps_check.check(module, sym)
                    path.write_bytes(data)

    def test_bus_stops_after_failed_probe(self):
        script = Path('tools/peripherals/bus-device.sh').read_text()
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory)/'probe'
            probe.write_text('#!/bin/sh\necho "$1"\nexit 1\n')
            probe.chmod(0o700)
            result = subprocess.run(['sh', '-c', 'cat() { for file do echo 0; done; }\n'+script],
                                    cwd=directory, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout.splitlines(), ['0', 'IDLE 0 0', 'goodix'])
