"""Single-run CP2A evidence, including overlapping console excerpts."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/gnss'))
from check_handshake import check
sys.path.pop(0)

IDLE = 'standby_pin=0 request=0 refs=0 messages=0 errors=0'
ACTIVE = 'standby_pin=1 request=0 refs=3 messages=0 errors=0'
RUN = f"""38ec3c97-ca30-4dd7-9e85-dd672cea4b03
{IDLE}
{ACTIVE}
exit=124
lhd_wake acquire LHD errno=0
12-25 07:53:57.818 2884 2884 V lhd : GlLhdInterface::Init(test.conf)
12-25 07:53:57.863 2884 2884 D lhd : Bbd::Open(/dev/bbd_control)/60 fd=7
12-25 07:53:57.863 2884 2884 D lhd : Bbd::Open(/dev/ttyBCM)/60 fd=8
lhd_wake release LHD errno=0
12-25 07:53:58.706 2884 2884 I lhd : ILhEngineCb::OnLhReady()
12-25 07:53:58.706 2884 2884 D lhd : OnGnssControlCb(ESW:READY)
12-25 07:54:09.797 2884 2884 D lhd : Bbd::Control/244 Lhd-->bbd_control "ESW:CRASHED"[12]
12-25 07:53:58.093 2884 2884 I lhd : OpenFirmwareFile(/tmp/SensorHub.patch) OK
12-25 07:53:58.500 2884 2884 I lhd : asic_version=0x004776A0 and rom_version=408635
12-25 07:53:58.655 2884 2884 I lhd : Patch loaded and verified (02/02 - 100%)
12-25 07:53:58.655 2884 2884 I lhd : OnFirmwareDownloadDone() bOk=1 ulAsicVersion = 0x054776A0
{IDLE}
RESTORED
"""


class HandshakeTest(unittest.TestCase):
    def test_receiver_ready(self):
        report = check(RUN)
        self.assertEqual(report['ready_ms'], 888)
        self.assertTrue(report['shutdown_notice'])
        self.assertEqual(report['spi_delta'], 0)

    def test_reject_incomplete_or_failed_runs(self):
        for before, after in (
            ('RESTORED', ''), ('exit=124', 'exit=137'), (ACTIVE, IDLE),
            ('ESW:READY', 'ESW:NOTREADY'), ('07:54:09', '07:54:01'),
            ('verified', 'failed'), ('bOk=1', 'bOk=0'), ('0x004776A0', '0x004775A0'),
            ('0x054776A0', '0x054775A0'), ('SensorHub.patch', 'unknown.patch'),
            ('release LHD errno=0', 'release LHD errno=5'), ('fd=8', 'fd=-1'),
            (ACTIVE, ACTIVE.replace('errors=0', 'errors=1')), ('07:53:58.093', '07:53:58.888'),
            (IDLE+'\nRESTORED', ACTIVE+'\nRESTORED'), ('2884 2884 V', '1000 1000 V'),
        ):
            with self.subTest(before=before, after=after), self.assertRaises(ValueError):
                check(RUN.replace(before, after))
        with self.assertRaises(ValueError):
            check(RUN + RUN)

    def test_reject_wrong_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'log'
            log.write_text(RUN)
            proc = subprocess.run([sys.executable, ROOT/'tools/gnss/check_handshake.py',
                                   log, '--patch', log], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn('wrong SensorHub.patch digest', proc.stderr)
