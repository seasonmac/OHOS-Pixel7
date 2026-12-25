"""Receiver diagnostics must never emit vendor arguments or raw sentences."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.gnss.session_result import receiver_summary


class ReceiverTest(unittest.TestCase):
    def test_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'filter'
            src = Path(__file__).resolve().parents[1]/'tools/gnss'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I'+str(src),
                            '-x', 'c', '-', '-o', exe], text=True, check=True, input=r"""
#include "session_events.c"
int main(void)
{
    classify(NULL);
    classify("private-text");
    classify("getCustPatchVersion: Fail to parse patch /efs/sec_efs/sensorhub_urgent_fw.patch");
    classify("LH Patch download Progress: Patch loaded and verified (02/02 - 100%)");
    classify("GlMeSrdSatTrackMgr::private-identifier");
    classify("GLL CB: GlReqOnStart(private-argument)");
    classify("OnBeforeRequestStart: load_properties error");
    classify("OnChipReset");
}
""")
            result = subprocess.run([exe], capture_output=True, check=True, text=True, timeout=3)
            self.assertFalse(result.stdout)
            self.assertEqual(result.stderr.splitlines(),
                             ['rx_optional_patch_missing', 'rx_patch_verified', 'rx_tracking_manager',
                              'rx_gll_start', 'rx_property_load_error', 'OnChipReset'])

    def test_counter_deltas(self):
        sample = """receiver=before pin=0 refs=0 irq=20 pps=1 messages=0 errors=0
receiver=client pin=1 refs=3 irq=120 pps=1 messages=0 errors=0
receiver=active pin=1 refs=3 irq=140 pps=1 messages=0 errors=0
receiver=after pin=1 refs=3 irq=151 pps=1 messages=0 errors=0
rx_patch_verified
rx_download_done
rx_ready"""
        self.assertEqual(receiver_summary(sample),
                         'receiver_firmware=verified active_samples=1 irq_delta=31 pps_delta=0 spi_delta=0')
        self.assertIn('firmware=unconfirmed', receiver_summary(sample.replace('rx_ready', '')))
        self.assertIn('irq_delta=unavailable', receiver_summary(sample.replace('irq=140', 'irq=-1')))
        with self.assertRaises(ValueError):
            receiver_summary(sample.replace('errors=0', 'errors=1', 1))
        with self.assertRaises(ValueError):
            receiver_summary(sample.replace('receiver=after', 'receiver=active'))
