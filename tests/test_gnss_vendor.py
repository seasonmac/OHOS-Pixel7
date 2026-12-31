"""Check table validation off-device without loading a GNSS provider."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class GnssVendorTest(unittest.TestCase):
    def test_arm64_layout_and_slots(self):
        src = Path(__file__).resolve().parents[1] / 'tools/gnss'
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'abi'
            subprocess.run(['cc', '-std=c11', '-I'+str(src), '-Wall', '-Wextra', '-Werror',
                            '-x', 'c', '-', '-ldl', '-o', exe], input=r'''
#define main device_probe
#include "vendor_probe.c"
#undef main
#include <assert.h>
static void never_called(void) { assert(0); }
int main(void) {
    Table t = {0};
    assert(inspect(NULL) == 10);
    assert(inspect(&t) == 11);
    t.size = sizeof(t);
    for (unsigned i=0; i<11; ++i) t.slots[i] = never_called;
    assert(inspect(&t) == 0);
    for (unsigned i=0; i<11; ++i) {
        t.slots[i] = NULL;
        assert(inspect(&t) == 12);
        t.slots[i] = never_called;
    }
}
''', text=True, check=True)
            proc = subprocess.run([exe], capture_output=True, text=True, check=True)
            names = [s.split('=')[1] for s in proc.stdout.splitlines() if s.startswith('missing=')]
            self.assertEqual(len(set(names)), 11)
            self.assertEqual(names[:4], ['enableGnss','disableGnss','startGnss','stopGnss'])
            self.assertEqual(names[-1], 'getGnssModuleIface')
