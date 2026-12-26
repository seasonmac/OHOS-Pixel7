"""Exercise real broker admission, fork, reaping and signals without a receiver."""
from pathlib import Path
import signal
import socket
import struct
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/'tools/gnss'
START, READY, STOP, STOPPED, ERROR = 0x50474e31, 1, 3, 4, 5


def frame(kind, value=0):
    return struct.pack('=II', kind, value)


# macOS has no abstract AF_UNIX, SO_PEERCRED, accept4 or AF_UNIX seqpacket.
# Keep real Unix connections, fork, PID lifetimes and FD9. Only replace the
# endpoint/platform details, sysfs and the final hardware process.
HOST = r"""
#define _GNU_SOURCE
#define GNSS_MULTI_SESSION
#include "broker_ipc.h"
#include <assert.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/stat.h>
#include <sys/wait.h>
static socklen_t address(struct sockaddr_un *a)
{
    a->sun_family = AF_UNIX;
    strcpy(a->sun_path, "endpoint");
    unlink("endpoint");
    return sizeof(*a);
}
static int harness(char **args)
{
    assert(!strcmp(args[2], "handle"));
    alarm(4);
    FILE *f = fopen("starts", "a");
    fprintf(f, "%s\n", args[3]);
    fclose(f);
    Header h = {READY, 0};
    assert(send(BROKER_FD, &h, sizeof(h), MSG_NOSIGNAL) == sizeof(h));
    int ok = recv(BROKER_FD, &h, sizeof(h), 0) == sizeof(h) && h.kind == STOP;
    usleep(50000);
    fclose(fopen("cleaned", "a"));
    return !ok || !strcmp(args[3], "5000");
}
// Test timeout only: shorten the supervisor wait, not the real worker path.
// Record any short periodic polling so wakeup regressions are observable.
static int observePoll(struct pollfd *p, nfds_t count, int ms)
{
    if (ms >= 0 && ms < 1000) fclose(fopen("periodic", "a"));
    if (ms >= 100000 && !access("stall", F_OK)) ms = 300;
    return poll(p, count, ms);
}
static int deviceStat(const char *path, struct stat *st)
{
    assert(!strcmp(path, "/dev/ttyBCM") || !strcmp(path, "/dev/bbd_control"));
    return lstat(path + 5, st) ? stat("/dev/null", st) : stat(path + 5, st);
}
#define stat(path,st) deviceStat(path,st)
#define poll observePoll
#define main broker_main
#define geteuid() 0
#define brokerAddress address
#define brokerPeer(fd,uid) ((uid) == LOCATION_UID && access("deny", F_OK))
#define socket(domain,type,protocol) socket(domain, SOCK_STREAM, protocol)
#define accept4(fd,a,b,c) accept(fd,a,b)
#define syscall(...) 0
#define execve(file,argv,env) ((void)(file),(void)(env),_exit(harness(argv)))
#define open(path,flags) open(strstr(path, "wake_lock") ? "wake" : "idle",flags)
#define lstat(path,st) lstat("dirty",st)
#include "broker.c"
#undef main
int main(int argc, char **argv) { return broker_main(argc, argv); }
"""


class MultiBrokerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        with socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.bind(str(Path(work.name)/'check'))
            except PermissionError as error:
                raise unittest.SkipTest(f'local AF_UNIX bind denied by host: {error}')
        cls.exe = Path(work.name)/'broker'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I'+str(SRC),
                        '-x', 'c', '-', '-o', cls.exe], input=HOST, text=True, check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'idle').write_text('0\n')
        (self.root/'wake').write_text('\n')

    def start(self, multi=True):
        self.proc = subprocess.Popen([self.exe, *(['--multi'] if multi else [])], cwd=self.root,
                                     stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.proc.stdout.close)
        self.addCleanup(self.finish)
        expected = 'multi_armed' if multi else 'armed'
        self.assertEqual(self.proc.stdout.readline().strip(), 'receiver_broker='+expected)

    def finish(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=5)

    def connect(self, retry=False):
        deadline = time.monotonic()+2
        while True:
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(2)
            try:
                s.connect(str(self.root/'endpoint'))
                self.addCleanup(s.close)
                return s
            except OSError:
                s.close()
                if not retry or time.monotonic() >= deadline:
                    raise
                time.sleep(.02)

    def request(self, rate=1000, retry=False):
        sock = self.connect(retry)
        sock.sendall(frame(START, rate))
        self.assertEqual(sock.recv(8), frame(READY))
        return sock

    def test_no_automatic_start_and_busy_rejected(self):
        self.start()
        for bad in (frame(STOP), frame(START), frame(START, 60001)):
            s = self.connect()
            s.sendall(bad)
            self.assertFalse(s.recv(8))
        (self.root/'deny').touch()
        self.assertFalse(self.connect().recv(8))
        (self.root/'deny').unlink()
        self.assertFalse((self.root/'starts').exists())
        for interval in (1, 1000, 60000):
            s = self.request(interval)
            with self.assertRaises(OSError):
                self.connect()
            s.sendall(frame(STOP))
            self.assertEqual(s.recv(8), frame(STOPPED))
            self.assertTrue((self.root/'cleaned').exists())
        self.assertEqual((self.root/'starts').read_text().splitlines(), ['1', '1000', '60000'])
        self.finish()
        self.assertEqual(self.proc.returncode, 0)
        self.assertFalse((self.root/'periodic').exists())

    def test_driver_startup_race_retries_only_on_explicit_request(self):
        self.start()
        def unavailable():
            sock = self.connect()
            sock.sendall(frame(START, 1000))
            self.assertEqual(sock.recv(8), frame(ERROR))
            self.assertFalse(sock.recv(8))
            self.assertIsNone(self.proc.poll())
            self.assertFalse((self.root/'starts').exists())
        for device in ('ttyBCM', 'bbd_control'):
            path = self.root/device
            path.symlink_to('absent')
            unavailable()
            path.unlink()
            path.touch()  # A regular file is also invalid.
            unavailable()
            path.unlink()
        idle = self.root/'idle'
        idle.unlink()
        unavailable()
        idle.write_text('1\n')
        unavailable()
        idle.write_text('0\n')
        time.sleep(.08)
        self.assertFalse((self.root/'starts').exists())
        sock = self.request(2000)
        sock.sendall(frame(STOP))
        self.assertEqual(sock.recv(8), frame(STOPPED))
        self.assertEqual((self.root/'starts').read_text(), '2000\n')
        self.assertFalse((self.root/'periodic').exists())

    def test_driver_disappears_after_start_still_disarms(self):
        self.start()
        sock = self.request()
        (self.root/'idle').unlink()
        sock.sendall(frame(STOP))
        self.assertEqual(sock.recv(8), frame(ERROR))
        self.assertEqual(self.proc.wait(timeout=3), 4)

    def test_success_with_residual_resources_is_not_acknowledged(self):
        self.start()
        s = self.request()
        (self.root/'dirty').touch()
        s.sendall(frame(STOP))
        self.assertEqual(s.recv(8), frame(ERROR))
        self.assertEqual(self.proc.wait(timeout=3), 4)

    def test_stalled_handle_disarms_and_is_reaped(self):
        self.start()
        (self.root/'stall').touch()
        s = self.request()
        self.assertFalse(s.recv(8))
        self.assertEqual(self.proc.wait(timeout=3), 5)
        self.assertFalse((self.root/'cleaned').exists())

    def test_success_with_lingering_wake_lock_is_rejected(self):
        self.start()
        s = self.request()
        (self.root/'wake').write_text('panther_gnss_LHD\n')
        s.sendall(frame(STOP))
        self.assertEqual(s.recv(8), frame(ERROR))
        self.assertEqual(self.proc.wait(timeout=3), 4)

    def test_disconnect_failure_and_reconnect(self):
        self.start()
        self.request().close()
        failed = self.request(5000, retry=True)
        failed.sendall(frame(STOP))
        self.assertEqual(failed.recv(8), frame(ERROR))
        ok = self.request()
        ok.sendall(frame(STOP))
        self.assertEqual(ok.recv(8), frame(STOPPED))

    def test_unclean_exit_disarms(self):
        self.start()
        dirty = self.request(5000)
        (self.root/'wake').write_text('panther_gnss_session\n')
        dirty.sendall(frame(STOP))
        self.assertEqual(dirty.recv(8), frame(ERROR))
        self.assertEqual(self.proc.wait(timeout=3), 4)

    def test_signal_waits_for_cleanup(self):
        self.start()
        s = self.request()
        self.proc.send_signal(signal.SIGTERM)
        self.assertFalse(s.recv(8))
        self.assertEqual(self.proc.wait(timeout=3), 0)
        self.assertTrue((self.root/'cleaned').exists())

    def test_no_argument_is_still_one_shot(self):
        self.start(False)
        s = self.request()
        s.sendall(frame(STOP))
        self.assertEqual(s.recv(8), frame(STOPPED))
        self.assertEqual(self.proc.wait(timeout=3), 0)
