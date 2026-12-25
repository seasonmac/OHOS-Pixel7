"""Exercise only the private GPS RIL endpoint. No vendor binaries needed."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class OfflineRilTest(unittest.TestCase):
    def test_local_registration_and_modem_unavailable(self):
        src = Path(__file__).resolve().parents[1] / 'tools/gnss'
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'ril'
            subprocess.run(['cc', '-std=c11', '-I'+str(src), '-Wall', '-Wextra', '-Werror',
                            '-x', 'c', '-', '-pthread', '-o', exe], text=True, check=True, input=r'''
#include "offline_ril.c"
#include <assert.h>
#include <stdlib.h>
static void unsolicited(uint32_t id, void *data, size_t size, uint32_t channel) {
    (void)id; (void)data; (void)size; (void)channel;
    abort();
}
static void response(uint32_t id, int status, void *data, size_t size, uint32_t channel) {
    (void)id; (void)status; (void)data; (void)size; (void)channel;
    abort();
}
int main(void) {
    assert(!RILC_Open() && !RILC_OpenV2("other"));
    void *h = RILC_OpenV2("GpsApi");
    assert(h && !RILC_OpenV2("GpsApi"));
    int filter[30] = {0};
    assert(RILC_SetIndicationFilter(h, filter, 30) == -2);
    assert(RILC_RegisterUnsolicitedHandler(NULL, unsolicited) == -3);
    assert(!RILC_RegisterUnsolicitedHandler(h, unsolicited));
    assert(local.callback == unsolicited);
    char payload[] = "PRIVATE";
    assert(RILC_Send(h, 216, payload, sizeof(payload), response, 0) == -2);
    assert(RILC_Send(h, 230, NULL, 0, NULL, 1) == -2);
    assert(RILC_Send(h, 230, NULL, 1, NULL, 0) == -3);
    assert(RILC_Reconnect(h) == -2);
    assert(!RILC_RegisterUnsolicitedHandler(h, NULL) && !local.callback);
    assert(!RILC_RegisterUnsolicitedHandler(h, unsolicited));
    assert(!RILC_Close(h) && !local.callback);
    assert(RILC_Close(h) == -3);
    assert(RILC_Send(h, 0, payload, 1, response, 0) == -3);
    assert(RILC_RegisterUnsolicitedHandler(h, unsolicited) == -3);
    assert(RILC_Reconnect(h) == -3);
    assert(RILC_SetIndicationFilter(h, NULL, 0) == -3);
    h = RILC_OpenV2("GpsApi");
    assert(h && !local.callback && !RILC_Close(h));
}
''')
            run = subprocess.run([exe], text=True, capture_output=True, check=True)
            self.assertFalse(run.stdout)
            self.assertNotIn('PRIVATE', run.stderr)
            self.assertIn('ril_local_callback', run.stderr)
            self.assertIn('ril_send_unavailable', run.stderr)
