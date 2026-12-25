"""Exercise CP2A lifecycle and privacy with synthetic headers only."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1] / 'tools/gnss'


class GnssClientTest(unittest.TestCase):
    def test_callbacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'test'
            subprocess.run(['cc', '-std=c11', '-I'+str(SRC), '-Wall', '-Wextra', '-Werror',
                            '-x', 'c', '-', '-ldl', '-pthread', '-o', exe], input=r"""
#define main client_entry
#include "gps_client.c"
#undef main
#include <assert.h>
static int stage, controls;
static int which;
static Callbacks *callbacks;
static void thread_body(void *arg) { *(int *)arg = 1; }
static int init(Callbacks *c) {
    assert(c->size == 144 && stage++ == 0);
    callbacks = c;
    int completed = 0;
    pthread_t t = c->thread("ipc", thread_body, &completed);
    assert(t && !pthread_join(t, NULL) && completed);
    return which == 13;
}
static int mode(int a, int b, unsigned c, unsigned d, unsigned e, bool f) {
    assert(stage++ == 1 && !a && !b && c == 1000 && !d && !e && !f);
    return which == 14;
}
static int extension(int id, const void *data, unsigned len) {
    assert(id == 46 && len == strlen(data));
    if (controls++ == 0) {
        assert(stage == 2 && !strcmp(data, "REPORT_CTRL=SVSTATUS_CB_ON\n"));
        return which == 20 ? -1 : 0;
    }
    assert(stage == 3 && !strcmp(data, "REPORT_CTRL=SVSTATUS_CB_OFF\n"));
    return which == 21 ? -1 : 0;
}
static void notify(unsigned code) {
    size_t header[] = {16, code};
    callbacks->status(header);
}
static int start(void) {
    assert(stage++ == 2);
    callbacks->nmea(0, "PRIVATE", 7);
    callbacks->request(true, true);
    notify(3); notify(1);
    if (which == 17) callbacks->status(NULL);
    if (which == 15) return -1;
    struct { size_t size; int count; char secret[12]; } pkt = {800, 0, "PRIVATE"};
    callbacks->gps_sv(&pkt);
    pkt.size = 2576;
    pkt.count = which == 17 ? 65 : which == 19 ? 0 : 9;
    callbacks->gnss_sv(&pkt);
    pkt.size = 112;
    pkt.count = which == 0 ? 1 : 0;
    callbacks->location(&pkt);
    return 0;
}
static int stop(void) {
    assert(stage++ == 3);
    notify(2); notify(4);
    size_t late[] = {112, 1};
    callbacks->location(late);
    return which == 16;
}
static void cleanup(void) {
    assert(stage == ((which == 14 || which == 20) ? 2 : 4));
    stage = 5;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    which = atoi(argv[1]);
    Api api = {.size=112, .init=init, .start=start, .stop=stop, .cleanup=cleanup, .mode=mode};
    assert(session(&api, extension, 0) == which);
    assert(stage == (which == 13 ? 1 : 5));
    api.size = 80;
    assert(session(&api, extension, 0) == 12);
}
""", text=True, check=True)
            for code in (0, 13, 14, 15, 16, 17, 18, 19, 20, 21):
                with self.subTest(code=code):
                    result = subprocess.run([exe, str(code)], capture_output=True, text=True, check=True)
                    self.assertNotIn('PRIVATE', result.stdout + result.stderr)
                    if code in (0, 17, 18, 19):
                        states = [line.split()[0] for line in result.stdout.splitlines()
                                  if line.startswith('gps_status=')]
                        self.assertEqual(states, ['gps_status=3', 'gps_status=1', 'gps_status=2', 'gps_status=4'])
                        self.assertIn('outside_session=1', result.stdout)
                        self.assertIn('valid=' + str(int(code == 0)), result.stdout)
                        self.assertIn('peak_sv=' + ('9' if code in (0, 18) else '0'), result.stdout)
                        self.assertIn('abi_errors=' + str(2 if code == 17 else 0), result.stdout)
