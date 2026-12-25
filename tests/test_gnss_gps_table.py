"""CP2A table rejection and pre-load digest guard. No vendor calls."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'tools/gnss'


class GpsTableTest(unittest.TestCase):
    def test_reject_unknown_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'gps.default.so').write_bytes(b'wrong version')
            digest = Path(tmp, 'sha256sum')
            digest.write_text('#!/bin/sh\nexec shasum -a 256 "$@"\n')
            digest.chmod(0o700)
            proc = subprocess.run(['sh', SOURCE/'gps-table.sh'], cwd=tmp,
                                  env=dict(os.environ, PATH=tmp+os.pathsep+os.environ['PATH']),
                                  text=True, capture_output=True)
            self.assertEqual(proc.returncode, 3)
            self.assertIn('unexpected gps.default.so', proc.stderr)

    def test_relocated_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'inspect'
            subprocess.run(['cc', '-std=c11', '-I'+str(SOURCE), '-Wall', '-Wextra', '-Werror',
                            '-x', 'c', '-', '-ldl', '-o', exe], input=r"""
#define main gps_probe
#include "gps_table.c"
#undef main
#include <assert.h>
int main(void) {
    Table t = {112, {
        0x28ccc, 0x28d54, 0x28d94, 0x29088, 0x29284, 0x29528, 0x297d8,
        0x29ac8, 0x29ae8, 0x29c90, 0x29f2c, 0x2a254, 0x2a4b8
    }};
    const uintptr_t base = 0x1234000000;
    assert(inspect(NULL, base) == 14);
    assert(inspect(&t, base) == 15);
    for (unsigned i = 0; i < 13; ++i) t.slots[i] += base;
    assert(inspect(&t, base) == 0);
    t.size = 80;
    assert(inspect(&t, base) == 14);
    t.size = 112;
    for (unsigned i = 0; i < 13; ++i) {
        uintptr_t saved = t.slots[i];
        t.slots[i] = 0;
        assert(inspect(&t, base) == 15);
        t.slots[i] = saved;
    }
}
""", text=True, check=True)
            result = subprocess.run([exe], text=True, capture_output=True, check=True)
            self.assertIn('slots=13', result.stdout)
