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
    classify("GlEngineImplStd::LoadComponents: Starting with ME on-chip");
    classify("GlEngineImplStd::LoadComponents: Starting with ME on-host");
    classify("GlEngineImplStd::LoadComponents: Starting with ME on-private");
    classify("GlDineCtrl::SetLnaMask(private)");
    classify("gll_sysevt_rpc_radio_report(private)");
    classify("gll_satrpt_rpc_trk_msmt:satId=private-identifier");
    classify("gll_sysevt_rpc_frequency_captured:there is no reference cnt in clk detected, private");
    classify("gll_sysevt_rpc_frequency_captured:TCXO offset from CNTIN is too big private");
    classify("gll_sysevt_rpc_frequency_captured:Tcxo Offset from Freq capture(private)");
    classify("GlLhdInterface::private SetPinMuxPpsOut --ignored because PpsEnable=false in lhd.conf");
    classify("Error stale PPS time (private)");
    classify("GlDineCtrl::SetRefClockParams(private)");
    classify("AGC report:: GPS: private");
    classify("GLL CB: GlReqOnMeas(private)");
}
""")
            result = subprocess.run([exe], capture_output=True, check=True, text=True, timeout=3)
            self.assertFalse(result.stdout)
            self.assertEqual(result.stderr.splitlines(),
                             ['rx_optional_patch_missing', 'rx_patch_verified', 'rx_tracking_manager',
                              'rx_gll_start', 'rx_property_load_error', 'OnChipReset',
                              'rx_me_loading', 'rx_me_chip', 'rx_me_loading', 'rx_me_host',
                              'rx_me_loading', 'rx_lna_request', 'rx_radio_report', 'rx_tracking_report',
                              'rx_clock_missing', 'rx_clock_offset_error', 'rx_clock_capture',
                              'rx_pps_mux_ignored', 'rx_pps_stale', 'rx_clock_request',
                              'rx_agc_report', 'rx_gll_meas'])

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
