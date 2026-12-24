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
