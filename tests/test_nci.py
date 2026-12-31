"""Run the real ST21NFC control flow with a scripted transport on the host."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TestNci(unittest.TestCase):
    def test_control(self):
        # Compile the same command handling and packet parser without opening any device.
        source = (ROOT/'tools/peripherals/nci.c').read_text()
        preamble = r'''
#include <string.h>
static unsigned pos, used;
static uint8_t stream[512];
static void append(uint8_t *data, size_t n) {
    memcpy(stream+used, data, n);
    used += n;
}
static ssize_t fake_read(int fd, void *data, size_t n) {
    if (fd != 9 || pos+n > used) return -1;
    memcpy(data, stream+pos, n);
    pos += n;
    return n;
}
static ssize_t fake_write(int fd, const void *data, size_t n) {
    return fd == 9 && ((n == 5 && !memcmp(data, "\x20\x01\x02\x00\x00", 5)) ||
                        (n == 4 && !memcmp(data, "\x20\x00\x01\x00", 4))) ? (ssize_t)n : -1;
}
#define open(...) 9
#define ioctl(...) 1
#define read fake_read
#define write fake_write
#define close(fd) (pos != used)
#define main probe
'''
        harness = r'''
#undef main
int main(int argc, char **argv) {
    int mode = argc > 1 ? argv[1][0] : 0;
    uint8_t boot[] = {0x60,0,5,1,1,0x20,2,0};
    uint8_t init[19] = {0x40,1,16};
    init[16] = 1;
    init[17] = 2;
    if (mode == 'x') init[18] = 1;
    if (mode == 's') init[3] = 1;
    uint8_t credit[] = {0x60,6,3,1,0,1};
    uint8_t vendor[33] = {0x6f,2,30};
    if (mode == 'v') vendor[1] = 7;
    uint8_t reset[] = {0x40,0,1,0,0x60,0,5,2,0,0x20,2,0};
    if (mode == 'c') reset[8] = 1;
    append(boot, sizeof boot);
    for (int i=0; i<2; ++i) {
        append(init, sizeof init);
        append(credit, sizeof credit);
        append(vendor, sizeof vendor);
        append(reset, sizeof reset);
    }
    return probe();
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'test'
            code = source.replace('static long millis', preamble+'\nstatic long millis') + harness
            subprocess.run(['cc', '-x', 'c', '-', '-o', exe], input=code, text=True, check=True)
            for mode, expected in [('p', 0), ('c', 7), ('v', 5), ('s', 5), ('x', 5)]:
                with self.subTest(mode=mode):
                    run = subprocess.run([exe, mode], text=True, capture_output=True)
                    self.assertEqual(run.returncode, expected, run.stdout+run.stderr)
                    self.assertEqual('INIT_OK' in run.stdout, expected in (0, 7))

    def test_duration_restore(self):
        source = r'''
#include <assert.h>
#include <string.h>
#include "duration.h"
static unsigned requests, writes, fault;
static uint16_t current = 1000;
static int transact(int fd, const uint8_t *cmd, size_t count, uint8_t *rsp) {
    assert(fd == 9);
    ++requests;
    if (fault == 1) return -1;
    if (count == 5) {
        assert(!memcmp(cmd, "\x20\x03\x02\x01\x00", 5));
        uint8_t data[] = {0x40, 3, 6, 0, 1, 0, 2, (uint8_t)current, (uint8_t)(current >> 8)};
        if (fault == 2) data[5] = 1;
        if (fault == 3) data[2] = 5;
        memcpy(rsp, data, sizeof data);
        return 0;
    }
    assert(count == 8 && !memcmp(cmd, "\x20\x02\x05\x01\x00\x02", 6));
    ++writes;
    uint8_t ack[] = {0x40, 2, 2, 0, 0};
    if (fault == 4) ack[3] = 1;
    if (!fault) current = cmd[6] | (cmd[7] << 8);
    memcpy(rsp, ack, sizeof ack);
    return 0;
}
int main(void) {
    assert(ensure_duration(9, transact, 1000) == 0 && requests == 1 && !writes);
    assert(ensure_duration(9, transact, 1010) == 1 && current == 1010 && writes == 1);
    current = 1000;
    assert(ensure_duration(9, transact, 1010) == 1 && current == 1010 && writes == 2);
    assert(ensure_duration(9, transact, 1010) == 0 && writes == 2);
    assert(ensure_duration(9, transact, 1000) == 1 && current == 1000 && writes == 3);
    for (fault = 1; fault <= 5; ++fault) {
        assert(ensure_duration(9, transact, 1010) == -1);
        assert(current == 1000);
    }
    assert(writes == 5);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'duration'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I', ROOT/'ports/phone/nfc', '-x', 'c', '-', '-o', exe],
                           input=source, text=True, check=True)
            subprocess.run([exe], check=True)
