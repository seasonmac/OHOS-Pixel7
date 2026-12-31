"""Compile the actual candidate policy with stand-ins for OHOS state and scan dispatch."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class HistoryScanTest(unittest.TestCase):
    def test_one_shot_and_fallback(self):
        root = Path(__file__).resolve().parents[1]
        patch = (root/'patches/0077-panther-wifi-history.patch').read_text()
        from ports.phone.wifi.delayed import delayed
        from ports.phone.wifi.miss import miss
        self.verify_policy(miss(patch), 4, diagnostic=True)
        self.verify_policy(patch, 1)
        self.verify_policy(delayed(patch), 4)
        with self.assertRaises(ValueError):
            delayed(delayed(patch))

    def verify_policy(self, patch, delay, diagnostic=False):
        additions = '\n'.join(line[1:] for line in patch.splitlines()
                              if line.startswith('+') and not line.startswith('+++'))
        body = additions[additions.index('bool ScanService::'):additions.index('#endif')+len('#endif')]
        dispatch = additions[additions.index('if (TryPantherHistoryScan'):]
        source = HARNESS.replace('POLICY_BODY', body).replace('DISPATCH_BODY', dispatch)
        source = source.replace('EXPECTED_DELAY', str(delay))
        if diagnostic:
            source = source.replace('++attempts;', 'assert(c.scanFreqs == std::vector<int>{2422}); ++attempts;')
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder)/'history'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Werror', '-x', 'c++', '-',
                            '-o', exe], input=source, text=True, check=True)
            subprocess.run([exe], check=True)


HARNESS = r"""
#include <algorithm>
#include <cstdint>
#include <cassert>
#include <cstring>
#include <string>
#include <vector>
#define WIFI_LOGI(message) ((void)0)
enum { MODE_STATE_OPEN = 1, SCAN_DEFAULT_TYPE = 0, SCAN_BAND_UNSPECIFIED = 5, WIFI_OPT_SUCCESS = 0 };
enum class ScanType { SCAN_TYPE_SYSTEMTIMER };
enum class OperateResState { DISCONNECT_DISCONNECTED };
enum class ScanBandType { SCAN_BAND_BOTH_WITH_DFS };
struct WifiChannelHelper {
    static WifiChannelHelper &GetInstance() { static WifiChannelHelper c; return c; }
    bool GetAvailableScanFreqs(ScanBandType, std::vector<int32_t>& out) {
        out = {5180, 2412, 2422, 2432};
        return true;
    }
};
struct ScanConfig {
    std::vector<int> scanFreqs, hiddenNetworkSsid;
    ScanType scanType;
    int scanBand, scanStyle;
    bool fullScanFlag;
};
struct WifiConfigCenter {
    bool pending = true;
    int screen = MODE_STATE_OPEN;
    static WifiConfigCenter &GetInstance() { static WifiConfigCenter c; return c; }
    bool IsNeedFastScan() { return pending; }
    void SetFastScan(bool state) { pending = state; }
    int GetScreenState() { return screen; }
};
struct ScanService {
    int m_instId = 0, staStatus = 0, full = 0, attempts = 0, count = 1, control = 0;
    bool scanStartedFlag = true, hidden = false, queue = true;
    std::string board = "panther";
    int GetParamValue(const char*, const char*, char *buf, size_t len) {
        board.copy(buf, len - 1);
        return board.size();
    }
    int ScanControlInner(ScanType, int&) { return control; }
    bool GetHiddenNetworkSsidList(std::vector<int>& out) {
        if (hidden) out.push_back(1);
        return true;
    }
    void GetSavedNetworkFreq(std::vector<int>& out) { out.resize(count, 2412); }
    bool SingleScan(ScanConfig& c) {
        assert(c.scanType == ScanType::SCAN_TYPE_SYSTEMTIMER && c.fullScanFlag);
        assert(c.scanBand == SCAN_BAND_UNSPECIFIED && c.scanStyle == SCAN_DEFAULT_TYPE);
        assert(c.scanFreqs.size() >= 1 && c.scanFreqs.size() <= 4);
        ++attempts;
        return queue;
    }
    bool TryPantherHistoryScan(int);
    int Scan(ScanType) { ++full; return WIFI_OPT_SUCCESS; }
    int trigger(int scanStyle = SCAN_DEFAULT_TYPE) {
        int scanTime = 20;
        DISPATCH_BODY
            assert(false);
        }
        return scanTime;
    }
};
POLICY_BODY
}
int main() {
    auto &state = WifiConfigCenter::GetInstance();
    for (int n : {1, 4}) {
        state = {};
        ScanService s;
        s.count = n;
        assert(s.trigger() == EXPECTED_DELAY && s.attempts == 1 && s.full == 0);
        assert(s.trigger() == 20 && s.full == 1 && s.attempts == 1);
    }
    for (int i = 0; i < 10; ++i) {
        state = {};
        ScanService s;
        switch (i) {
            case 0: s.board = "other"; break;
            case 1: s.count = 0; break;
            case 2: s.count = 5; break;
            case 3: s.hidden = true; break;
            case 4: s.control = 1; break;
            case 5: s.m_instId = 1; break;
            case 6: state.screen = 2; break;
            case 7: s.staStatus = 1; break;
            case 8: s.scanStartedFlag = false; break;
            case 9: s.queue = false; break;
        }
        assert(s.trigger() == 20 && s.full == 1 && s.attempts == (i == 9));
    }
}
"""


class HistoryCaptureTest(unittest.TestCase):
    def test_expected_variant_and_cleanup(self):
        from unittest.mock import patch
        from tools.wifi.history import analyze, STOCK, DELAYED
        boot = 'e9782723-faa7-460c-846d-5485c27b3bd4'
        raw = f'{boot}\nORIGINAL 906 3352\nBOUND 99\nONLINE 1234 {DELAYED} 99\n'
        for i in range(1,4):
            raw += (f'WakeupDevice is called\nCurrent State: AWAKE\nBEGIN {i}\n'
                    f'cycle\nEND {i}\nCurrent State: AWAKE\nTIMER 25.001 StartSystemTimerScan, scanTime: 4\n')
        raw += f'TRIAL_COMPLETE\nONLINE 2345 {STOCK} 3352\nRESTORED\n{boot}\n'
        with patch('tools.wifi.history.scan', return_value={'queued': 25.0}):
            self.assertEqual(len(analyze(raw, DELAYED)['cycles']), 3)
            with self.assertRaises(ValueError):
                analyze(raw)
            for bad in (raw.replace('RESTORED', 'UNMOUNT_FAILED'),
                        raw.replace('2345', '1234'), raw.replace('BOUND 99', 'BOUND 98'),
                        raw.replace('AWAKE', 'SLEEP', 1), raw.replace('scanTime: 4', 'scanTime: 1')):
                with self.assertRaises(ValueError):
                    analyze(bad, DELAYED)
