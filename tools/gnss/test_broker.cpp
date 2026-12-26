// Offline adapter and broker wire test. Synthetic satellite lists only, no receiver or fixes.
#include "broker_ipc.h"
#include <cassert>
#include <cerrno>
#include <ctime>
#include <fcntl.h>
#include <pthread.h>
#include <sys/wait.h>

static int testWait(pthread_cond_t *c, pthread_mutex_t *m, const timespec *)
{
    timespec deadline {};
    clock_gettime(CLOCK_REALTIME, &deadline);
    deadline.tv_sec += 2;
    return pthread_cond_timedwait(c, m, &deadline);
}

// macOS has no abstract AF_UNIX or AF_UNIX SOCK_SEQPACKET. Substitute
// only endpoint creation and kernel credentials with a datagram socketpair.
static int client = -1, attempts;
static bool authenticated;
static int openPairEndpoint(int, int, int)
{
    ++attempts;
    const int fd = client;
    client = -1;
    return fd;
}
static int testConnect(int, sockaddr *addr, socklen_t len)
{
    auto *a = reinterpret_cast<sockaddr_un *>(addr);
    assert(a->sun_family == AF_UNIX && a->sun_path[0] == 0);
    assert(len == offsetof(sockaddr_un, sun_path) + sizeof("panther.gnss.receiver.v1"));
    return 0;
}
#define GNSS_BROKER 1
#define pthread_cond_timedwait_monotonic_np testWait
#define socket(a,b,c) openPairEndpoint(a,0,c)
#define connect testConnect
#define brokerPeer(fd,uid) (authenticated && (uid) == 0)
#include "adapter.cpp"
#undef socket
#undef connect
#undef brokerPeer

static int events[8], count;
extern "C" int exerciseClient(int error, int report);

extern "C" void expireClient(int gate);
enum Expiry { NONE, AFTER, RACING, FAILED, DISABLE };

static void sessionTest(bool recovery, Expiry expiry = NONE)
{
    int pair[2], report[2], gate[2];
    assert(!pipe(gate));
    assert(!socketpair(AF_UNIX, SOCK_DGRAM, 0, pair) && !pipe(report));
    client = pair[0];
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        close(pair[0]);
        close(gate[1]);
        if (expiry != NONE) expireClient(dup(gate[0]));
        close(report[0]);
        assert(readStart(pair[1]) == 1000);
        assert(dup2(pair[1], WORKER_FD) == WORKER_FD);
        assert(!exerciseClient(-1, report[1]));
        if (expiry == RACING) {
            // An explicit STOP overlaps expiry, before recovery completes.
            Header h {};
            assert(recv(pair[1], &h, sizeof(h), 0) == sizeof(h));
            assert(h.kind == STOP && !h.value);
        }
        // HDI must not accept the HAL's cleanup alone if daemon recovery failed.
        Header result {recovery ? STOPPED : ERROR_REPORT, 0};
        assert(send(pair[1], &result, sizeof(result), 0) == sizeof(result));
        _exit(0);
    }
    close(pair[1]);
    close(report[1]);
    assert(!start(1));
    assert(start(1) == -EBUSY);
    close(gate[0]);
    if (expiry != NONE) {
        int before = attempts;
        assert(write(gate[1], "x", 1) == 1);
        if (expiry != RACING) {
            Guard guard(&state);
            while (!done) assert(!testWait(&changed, &state, nullptr));
            assert(stopped == recovery && channel == -1);
            assert(attempts == before);
        }
    }
    close(gate[1]);
    int rc = expiry == DISABLE ? disable() : stop(1);
    assert(rc == (recovery ? 0 : -EIO));
    assert(!stop(1));
    int exitCode, result;
    assert(waitpid(pid, &exitCode, 0) == pid && exitCode == 0);
    assert(read(report[0], &result, sizeof(result)) == sizeof(result) && result == 0);
    close(report[0]);
    int expected[] = {3, 1, 0, 0, 2, 64, 2, 4};
    assert(count == 8 && !memcmp(events, expected, sizeof(expected)));
    count = 0;
}

// The broker can signal a failed receiver without forwarding ENGINE_OFF.
// The framework should see one failed Stop, then a successful drain.
static void lostEngineOff()
{
    int pair[2];
    assert(!socketpair(AF_UNIX, SOCK_DGRAM, 0, pair));
    client = pair[0];
    Header frames[] = {{STATUS, 3}, {STATUS, 1}, {READY, 0}};
    for (const auto &h : frames) assert(send(pair[1], &h, sizeof(h), 0) == sizeof(h));
    assert(!start(1));
    assert(readStart(pair[1]) == 1000);
    Header error {ERROR_REPORT, 0};
    assert(send(pair[1], &error, sizeof(error), 0) == sizeof(error));
    {
        Guard guard(&state);
        while (!done) assert(!testWait(&changed, &state, nullptr));
    }
    close(pair[1]);
    assert(stop(1) == -EIO);
    assert(worker == -1 && channel == -1 && !stop(1));
    assert(count == 2 && events[0] == 3 && events[1] == 1);
    count = 0;
}

int main()
{
    alarm(10);
    GnssCallbackStruct callbacks {};
    callbacks.size = sizeof(callbacks);
    callbacks.gnssCallback.size = sizeof(callbacks.gnssCallback);
    callbacks.gnssCallback.gnssWorkingStatusUpdate = [](uint16_t *code) {
        assert(count < 8);
        events[count++] = *code;
    };
    callbacks.gnssCallback.satelliteStatusUpdate = [](GnssSatelliteStatus *info) {
        assert(count < 8 && info && info->size == sizeof(*info));
        const auto n = info->satellitesNum;
        assert(n == 0 || n == 2 || n == 64);
        for (int i = 0; i < static_cast<int>(n); ++i) {
            const auto &sv = info->satellitesList[i];
            assert(sv.size == sizeof(sv));
            if (n == 2) {
                assert(sv.satelliteId == (i ? 5 : 1) && sv.cn0 == (i ? 21 : 14));
                assert(sv.elevation == i * 20 && sv.azimuth == i * 80);
                assert(!sv.constellationCategory && !sv.carrierFrequency && !sv.satelliteAdditionalInfo);
            } else {
                assert(sv.satelliteId == i + 1 && sv.cn0 == i + 1 && sv.constellationCategory == 1);
                assert(sv.elevation == 45 && sv.azimuth == 90);
                assert(sv.satelliteAdditionalInfo == (i % 2 ? 12u : 0u));
                assert(sv.carrierFrequency == (i % 2 ? 1575420000.0f : 0.0f));
            }
        }
        events[count++] = n;
    };
    callbacks.gnssCallback.locationUpdate = [](GnssLocation *) { assert(false); };
    assert(start(1) == -EINVAL);
    assert(!enable(&callbacks));
    GnssConfigParameter cfg {};
    cfg.size = sizeof(cfg);
    cfg.startCategory = 1;
    cfg.u.gnssBasicConfig = {sizeof(GnssBasicConfigPara), 1000, 1};
    assert(!configure(&cfg) && !stop(1) && start(2) == -EINVAL && !attempts);
    int pair[2];
    assert(!socketpair(AF_UNIX, SOCK_DGRAM, 0, pair));
    assert(sendStart(pair[0], 0) && sendStart(pair[0], 60001));
    Header bogus[] = {{STOP, 1000}, {BROKER_START, 0}, {BROKER_START, 60001}};
    for (auto &h : bogus) {
        assert(send(pair[0], &h, sizeof(h), 0) == sizeof(h) && readStart(pair[1]) < 0);
    }
    client = pair[0];
    assert(start(1) == -ENOTCONN && !count && attempts == 1);
    Header request {};
    assert(recv(pair[1], &request, sizeof(request), MSG_DONTWAIT) <= 0);
    close(pair[1]);
    authenticated = true;
    sessionTest(false);
    sessionTest(true);
    assert(attempts == 3);
    for (int i = 0; i < 4; ++i) {
        sessionTest(true, AFTER);
        sessionTest(true, RACING);
        sessionTest(false, FAILED);
        sessionTest(true, DISABLE);
        assert(start(1) == -EINVAL);
        assert(!enable(&callbacks));
        sessionTest(true);
    }
    lostEngineOff();
    sessionTest(true);
    assert(!disable() && attempts == 25);
}
