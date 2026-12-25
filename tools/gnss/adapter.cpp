// SDK 23 OHOS GNSS vendor ABI. Android dependencies stay in a private worker.
#include "location_vendor_lib.h"
#include "gnss_ipc.h"
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using namespace OHOS::HDI::Location;
static_assert(sizeof(GnssVendorInterface) == 96 && sizeof(GnssVendorDevice) == 16);
static_assert(sizeof(GnssCallbackStruct) == 88 && sizeof(GnssBasicCallbackIfaces) == 64);
static_assert(sizeof(GnssLocation) == 88 && sizeof(SatelliteStatusInfo) == 32);
static_assert(sizeof(Header) == 8 && sizeof(Fix) == 40 && sizeof(Sv) == 20);
static_assert(static_cast<int>(GnssWorkingStatus::GNSS_WORKING_STATUS_POWER_OFF) == 4);

pthread_mutex_t lifecycle = PTHREAD_MUTEX_INITIALIZER;
pthread_mutex_t state = PTHREAD_MUTEX_INITIALIZER;
pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
struct Guard {
    pthread_mutex_t *m;
    explicit Guard(pthread_mutex_t *lock) : m(lock) { pthread_mutex_lock(m); }
    ~Guard() { pthread_mutex_unlock(m); }
};

GnssBasicCallbackIfaces cb {};
uint32_t interval = 1000;
int channel = -1;
pid_t worker = -1;
pthread_t reader;
bool enabled, ready, stopped, done;

bool dispatch(const Packet &pkt, size_t bytes)
{
    unsigned value = pkt.h.value;
    if (pkt.h.kind == STATUS && bytes == sizeof(Header) && value >= 1 && value <= 4) {
        uint16_t status = value;
        cb.gnssWorkingStatusUpdate(&status);
        return true;
    }
    if (pkt.h.kind == FIX && bytes == sizeof(Fix) && (value == 1 || value == 17)) {
        const Fix &fix = pkt.fix;
        if (!(fix.latitude >= -90 && fix.latitude <= 90 &&
              fix.longitude >= -180 && fix.longitude <= 180)) return false;
        GnssLocation out {};
        out.size = sizeof(out);
        out.fieldValidity = 3;
        out.latitude = fix.latitude;
        out.longitude = fix.longitude;
        if (fix.timeMs > 0) {
            out.fieldValidity |= 1U << 9;
            out.timeForFix = fix.timeMs;
        }
        if ((value & 16) && std::isfinite(fix.accuracy) && fix.accuracy >= 0) {
            out.fieldValidity |= 1U << 5;
            out.horizontalAccuracy = fix.accuracy;
        }
        if (cb.locationUpdate) cb.locationUpdate(&out);
        return true;
    }
    if (pkt.h.kind != SATELLITES || value > 64 || bytes != sizeof(Header) + value * sizeof(Sv))
        return false;
    GnssSatelliteStatus out {};
    out.size = sizeof(out);
    out.satellitesNum = value;
    for (unsigned i = 0; i < value; ++i) {
        const auto &src = pkt.sats.list[i];
        if (src.id <= 0 || src.constellation > 7 || src.flags > 15 ||
            !std::isfinite(src.cn0) || !std::isfinite(src.elevation) ||
            !std::isfinite(src.azimuth) || !std::isfinite(src.carrier)) return false;
        auto &dst = out.satellitesList[i];
        dst.size = sizeof(dst);
        dst.satelliteId = src.id;
        dst.constellationCategory = src.constellation;
        dst.cn0 = src.cn0;
        dst.elevation = src.elevation;
        dst.azimuth = src.azimuth;
        dst.carrierFrequency = src.carrier;
        dst.satelliteAdditionalInfo = src.flags;
    }
    if (cb.satelliteStatusUpdate) cb.satelliteStatusUpdate(&out);
    return true;
}

void *receive(void *)
{
    for (;;) {
        Packet p {};
        ssize_t n = recv(channel, &p, sizeof(p), MSG_TRUNC);
        if (n < 0 && errno == EINTR) continue;
        if (n < (ssize_t)sizeof(Header) || n > (ssize_t)sizeof(p)) break;
        if (n == sizeof(Header) && p.h.value == 0 && (p.h.kind == READY || p.h.kind == STOPPED)) {
            Guard guard(&state);
            if (p.h.kind == READY && !ready) ready = true;
            else if (p.h.kind == STOPPED && ready) { stopped = true; break; }
            else break;
            pthread_cond_broadcast(&changed);
        } else if (!dispatch(p, n)) break;
    }
    Guard guard(&state);
    done = true;
    pthread_cond_broadcast(&changed);
    return nullptr;
}

// A disposable private test directory is only allowed in the test build.
// The installed build accepts no caller-controlled executable or environment.
pid_t launch(int fd)
{
    char dir[PATH_MAX] = "/vendor/bin/panther_gnss";
#ifdef GNSS_TEST_DIR
    struct stat st {};
    if (!getcwd(dir, sizeof(dir)) || stat(dir, &st) || st.st_uid != geteuid() ||
        (st.st_mode & 0077) || strchr(dir, ':')) return -1;
#endif
    char program[PATH_MAX+32], library[PATH_MAX+32], env[PATH_MAX+64], rate[16];
    snprintf(program, sizeof(program), "%s/gps-client", dir);
    snprintf(library, sizeof(library), "%s/gps.default.so", dir);
    snprintf(env, sizeof(env), "LD_LIBRARY_PATH=%s:/vendor/panther", dir);
    snprintf(rate, sizeof(rate), "%u", interval);
    const char *args[] = {"/vendor/panther/linker64", program, library, "--ipc", rate, nullptr};
    const char *vars[] = {env, nullptr};
    pid_t pid = fork();
    if (pid != 0) return pid;
    if (fd == WORKER_FD ? fcntl(fd, F_SETFD, 0) < 0 : dup2(fd, WORKER_FD) < 0) _exit(125);
    int nullfd = open("/dev/null", O_RDWR);
    if (nullfd < 0 || dup2(nullfd, 0) < 0 || dup2(nullfd, 1) < 0 || dup2(nullfd, 2) < 0) _exit(125);
    // Linux 6.1 on panther. No inherited HDF, binder, or unrelated device FDs.
    if (syscall(SYS_close_range, 4U, ~0U, 0U)) _exit(125);
    execve(args[0], const_cast<char **>(args), const_cast<char **>(vars));
    _exit(126);
}

bool waitEvent(bool starting)
{
    Guard guard(&state);
    timespec until {};
    clock_gettime(CLOCK_MONOTONIC, &until);
    until.tv_sec += starting ? 4 : 2;
    while (!done && !(starting && ready)) {
        if (pthread_cond_timedwait_monotonic_np(&changed, &state, &until)) return false;
    }
    return starting ? ready && !done : stopped && done;
}

int finish()
{
    if (worker <= 0) return 0;
    Header stop {STOP, 0};
    bool ok = send(channel, &stop, sizeof(stop), MSG_NOSIGNAL | MSG_DONTWAIT) == sizeof(stop)
        && waitEvent(false);
    shutdown(channel, SHUT_RDWR);
    pthread_join(reader, nullptr);
    close(channel);
    channel = -1;
    int status = 0;
    pid_t result;
    for (int i = 0; ; ++i) {
        result = waitpid(worker, &status, WNOHANG);
        if (result == worker || (result < 0 && errno != EINTR)) break;
        if (i == 25) {
            kill(worker, SIGKILL);
            while (waitpid(worker, &status, 0) < 0 && errno == EINTR) {}
            ok = false;
            break;
        }
        usleep(10000);
    }
    worker = -1;
    return ok && result > 0 && WIFEXITED(status) && !WEXITSTATUS(status) ? 0 : -EIO;
}

int enable(GnssCallbackStruct *arg)
{
    Guard guard(&lifecycle);
    // GetGnssBasicCallbackMethods in the pinned HDI puts the OUTER size in
    // this field. Accept both encodings, still copy only the 64-byte subtable.
    if (!arg || arg->size != sizeof(*arg) ||
        (arg->gnssCallback.size != sizeof(cb) && arg->gnssCallback.size != sizeof(*arg)) ||
        !arg->gnssCallback.gnssWorkingStatusUpdate) return -EINVAL;
    if (worker > 0) return -EBUSY;
    cb = arg->gnssCallback;
    enabled = true;
    return 0;
}
int disable()
{
    Guard guard(&lifecycle);
    int rc = finish();
    cb = {};
    enabled = false;
    interval = 1000;
    return rc;
}
int configure(GnssConfigParameter *arg)
{
    Guard guard(&lifecycle);
    if (!arg || arg->startCategory != 1 || arg->u.gnssBasicConfig.size != sizeof(GnssBasicConfigPara) ||
        arg->u.gnssBasicConfig.gnssMode != 1 || arg->u.gnssBasicConfig.minInterval > 60000)
        return -EINVAL;
    if (worker > 0) return -EBUSY;
    interval = arg->u.gnssBasicConfig.minInterval;
    if (!interval) interval = 1000;
    return 0;
}
int start(uint32_t category)
{
    Guard guard(&lifecycle);
    if (!enabled || category != 1) return -EINVAL;
    if (worker > 0) return -EBUSY;
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair)) return -errno;
    ready = stopped = done = false;
    channel = pair[0];
    worker = launch(pair[1]);
    close(pair[1]);
    if (worker <= 0 || pthread_create(&reader, nullptr, receive, nullptr)) {
        close(channel);
        channel = -1;
        if (worker > 0) {
            kill(worker, SIGKILL);
            while (waitpid(worker, nullptr, 0) < 0 && errno == EINTR) {}
        }
        worker = -1;
        return -EIO;
    }
    if (waitEvent(true)) return 0;
    finish();
    return -EIO;
}
int stop(uint32_t category)
{
    Guard guard(&lifecycle);
    return category == 1 ? finish() : -EINVAL;
}
const GnssVendorInterface table {
    sizeof(table), enable, disable, start, stop,
    [](int, GnssReferenceInfo *) { return -ENOTSUP; }, configure, [](uint16_t) {},
    [](char *, int) { return -ENOTSUP; }, [] { return -ENOTSUP; }, [] {},
    [](int) -> const void * { return nullptr; }
};
}
extern "C" {
__attribute__((visibility("default"))) OHOS::HDI::Location::GnssVendorDevice GnssVendorInterface {
    sizeof(OHOS::HDI::Location::GnssVendorDevice), [] { return &table; }
};
}
