"""Check IPC framing without location, satellite samples or receiver access."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/'tools/gnss'


class AdapterTest(unittest.TestCase):
    def test_control_packets(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'ipc'
            subprocess.run(['cc', '-std=c11', '-I'+str(SRC), '-Wall', '-Wextra', '-Werror',
                            '-x', 'c', '-', '-pthread', '-ldl', '-o', exe], text=True, check=True,
                           input=r"""
#define main gps_entry
#include "gps_client.c"
#undef main
#include <assert.h>
_Static_assert(sizeof(Header) == 8 && sizeof(Fix) == 40 && sizeof(Sv) == 20, "wire layout");
static void check_control(int fd, unsigned kind, unsigned value)
{
    Header header;
    assert(recv(fd, &header, sizeof(header), 0) == sizeof(Header));
    assert(header.kind == kind && header.value == value);
}
int main(void)
{
    int pair[2];
    // macOS lacks Unix seqpacket. Datagrams preserve the packet boundaries here.
    assert(!socketpair(AF_UNIX, SOCK_DGRAM, 0, pair));
    assert(dup2(pair[0], WORKER_FD) == WORKER_FD);
    ipc = true;
    control(READY, 0);
    check_control(pair[1], READY, 0);
    Header h = {READY, 0};
    assert(send(pair[1], &h, sizeof(h), 0) == sizeof(h));
    assert(!awaitStop(ms()));
    h = (Header){STOP, 0};
    assert(send(pair[1], &h, sizeof(h), 0) == sizeof(h));
    assert(awaitStop(ms()));
    control(STOPPED, 0);
    check_control(pair[1], STOPPED, 0);
    assert(!channelFailed);
    close(WORKER_FD);
    control(READY, 0);
    assert(channelFailed);
}
""")
            subprocess.run([exe], timeout=3, check=True)

    def test_real_abi(self):
        header = Path(os.environ.get('GNSS_VENDOR_HEADER', ROOT/'out/cp2a/location_vendor_lib.h'))
        sdk = Path(os.environ.get('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
        if not header.is_file() or not (sdk/'llvm/bin/clang++').is_file():
            self.skipTest('requires SDK 23 and matching private build tree header')
        self.assertEqual(hashlib.sha256(header.read_bytes()).hexdigest(),
                         'f0df806ff59b5cad6a793a25191b36f546e77c72afb638681fbe1261e39035b5')
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp)/'vendorGnssAdapter.so'
            for flags in ([], ['-DGNSS_TEST_DIR'], ['-DGNSS_BROKER']):
                subprocess.run([sdk/'llvm/bin/clang++', '--target=aarch64-linux-ohos',
                                '--sysroot='+str(sdk/'sysroot'), '-std=c++17', '-Wall', '-Wextra',
                                '-Werror', '-O2', '-s', '-fno-exceptions', '-fno-rtti', '-nostdlib++',
                                '-I'+str(header.parent), '-shared', '-fPIC', '-fvisibility=hidden',
                                '-Wl,-z,defs', *flags, SRC/'adapter.cpp', '-o', lib], check=True)
                elf = subprocess.check_output([sdk/'llvm/bin/llvm-readelf', '-d', '-Ws', lib], text=True)
                self.assertRegex(elf, r'16 OBJECT\s+GLOBAL\s+DEFAULT\s+\d+ GnssVendorInterface')
                self.assertEqual(elf.count('(NEEDED)'), 1)
                self.assertIn('[libc.so]', elf)
                if '-DGNSS_BROKER' in flags:
                    for symbol in ('connect', 'getsockopt'):
                        self.assertRegex(elf, r'UND ' + symbol + r'\b')
                    self.assertNotRegex(elf, r'UND (execve|fork|waitpid|kill)\b')

    def test_lifecycle_without_gnss_samples(self):
        header = Path(os.environ.get('GNSS_VENDOR_HEADER', ROOT/'out/cp2a/location_vendor_lib.h'))
        if not header.is_file():
            self.skipTest('requires build tree location_vendor_lib.h')
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'lifecycle'
            subprocess.run(['c++', '-std=c++17', '-I'+str(SRC), '-I'+str(header.parent),
                            '-pthread', '-Wall', '-Wextra', '-Werror', '-x', 'c++', '-',
                            '-o', exe], text=True, check=True, input=r"""
#include "location_vendor_lib.h"
#include "gnss_ipc.h"
#include <unistd.h>
#include <sys/syscall.h>
#include <pthread.h>
#include <cassert>
#include <cerrno>
#include <ctime>
#include <initializer_list>
// Exercise the SDK adapter with a child that acknowledges control packets
// only. Never exec the Android linker or manufacture a receiver report.
static bool failStartup;
static int exercise(int fd)
{
    Header h {failStartup ? ERROR_REPORT : READY, 0};
    if (send(fd, &h, sizeof(h), 0) != sizeof(h) || failStartup) return 1;
    if (recv(fd, &h, sizeof(h), 0) != sizeof(h) || h.kind != STOP) return 2;
    h = {STOPPED, 0};
    return send(fd, &h, sizeof(h), 0) == sizeof(h) ? 0 : 3;
}
static int testWait(pthread_cond_t *c, pthread_mutex_t *m, const timespec *)
{
    timespec deadline {};
    clock_gettime(CLOCK_REALTIME, &deadline);
    deadline.tv_sec += 2;
    return pthread_cond_timedwait(c, m, &deadline);
}
#ifdef __APPLE__
#define SOCK_CLOEXEC 0
#undef SOCK_SEQPACKET
#define SOCK_SEQPACKET SOCK_DGRAM
#endif
#define pthread_cond_timedwait_monotonic_np testWait
#define syscall(...) 0
#define execve(file, argv, envp) ((void)(file), (void)(argv), (void)(envp), _exit(exercise(WORKER_FD)))
#include "adapter.cpp"

int main()
{
    using namespace OHOS::HDI::Location;
    const auto *api = ::GnssVendorInterface.getGnssInterface();
    assert(api && api->size == 96);
    assert(api->startGnss(1) != 0 && api->enableGnss(nullptr) != 0);
    GnssCallbackStruct callbacks {};
    callbacks.size = sizeof(callbacks);
    callbacks.gnssCallback.gnssWorkingStatusUpdate = [](uint16_t *) { assert(false); };
    assert(api->enableGnss(&callbacks) != 0);
    for (size_t size : {sizeof(callbacks), sizeof(callbacks.gnssCallback)}) {
        callbacks.gnssCallback.size = size;
        assert(api->enableGnss(&callbacks) == 0);
        assert(api->startGnss(2) != 0);
        assert(api->startGnss(1) == 0);
        assert(api->startGnss(1) != 0);
        assert(api->stopGnss(1) == 0);
        assert(api->startGnss(1) == 0);
        assert(api->disableGnss() == 0);
        assert(api->startGnss(1) != 0);
    }
    failStartup = true;
    assert(!api->enableGnss(&callbacks));
    assert(api->startGnss(1) != 0);
    assert(!api->disableGnss());
}
""")
            subprocess.run([exe], check=True, timeout=10)

    def test_disconnect_and_callback_reentry(self):
        header = Path(os.environ.get('GNSS_VENDOR_HEADER', ROOT/'out/cp2a/location_vendor_lib.h'))
        if not header.is_file():
            self.skipTest('requires build tree location_vendor_lib.h')
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'disconnect'
            obj = Path(tmp)/'worker.o'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-c',
                            SRC/'test_ipc_worker.c', '-o', obj], check=True)
            subprocess.run(['c++', '-std=c++17', '-pthread', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(header.parent), '-DTEST_CLIENT', SRC/'test_adapter_disconnect.cpp',
                            obj, '-ldl', '-o', exe],
                           check=True)
            subprocess.run([exe], timeout=15, check=True)
            subprocess.run(['c++', '-std=c++17', '-pthread', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(header.parent), SRC/'test_broker.cpp', obj, '-ldl',
                            '-o', exe], check=True)
            subprocess.run([exe], timeout=15, check=True)
