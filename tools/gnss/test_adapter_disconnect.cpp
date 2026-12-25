// Host-only protocol and teardown tests. No Android loader, receiver or fixes.
// Build with c++ -std=c++17 -pthread -Iout/cp2a tools/gnss/test_adapter_disconnect.cpp
#include "location_vendor_lib.h"
#include "gnss_ipc.h"
#include <unistd.h>
#include <sys/syscall.h>
#include <pthread.h>
#include <cassert>
#include <cerrno>
#include <ctime>
#include <atomic>
#include <csignal>
#include <sys/wait.h>

enum Scenario { NORMAL, UNEXPECTED_STOP, MALFORMED, BAD_EXIT, STUCK };
static Scenario scenario;
#ifdef TEST_CLIENT
extern "C" int exerciseClient(int, int);
static int report[2];
static void checkResult(int expected)
{
    int result;
    assert(read(report[0], &result, sizeof(result)) == sizeof(result) && result == expected);
}
static int clientError = -1;
#endif
static std::atomic<int> reentered {0};
static int exercise(int fd)
{
#ifdef TEST_CLIENT
    if (clientError >= 0) return exerciseClient(clientError, report[1]);
#endif
    // A real callback can arrive synchronously in the HAL's start() before
    // READY and again in stop(). Exercise re-entry at both lock boundaries.
    Header status {STATUS, 3}, readyMsg {READY, 0}, ack {STOPPED, 0};
    if (send(fd, &status, sizeof(status), 0) != sizeof(status) ||
        send(fd, &readyMsg, sizeof(readyMsg), 0) != sizeof(readyMsg)) return 1;
    Header h {};
    if (recv(fd, &h, sizeof(h), 0) != sizeof(h)) return 2;
    if (scenario == MALFORMED || scenario == UNEXPECTED_STOP) {
        const size_t n = scenario == MALFORMED ? 1 : sizeof(ack);
        if (send(fd, &ack, n, 0) != static_cast<ssize_t>(n)) return 3;
        return 0;
    }
    if (h.kind != STOP) return 4;
    status.value = 4;
    if (send(fd, &status, sizeof(status), 0) != sizeof(status) ||
        send(fd, &ack, sizeof(ack), 0) != sizeof(ack)) return 5;
    if (scenario == STUCK) sleep(30);
    return scenario == BAD_EXIT ? 6 : 0;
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

static void callback(uint16_t *)
{
    assert(start(1) == -EDEADLK);
    assert(stop(1) == -EDEADLK);
    assert(disable() == -EDEADLK);
    assert(enable(nullptr) == -EDEADLK);
    assert(configure(nullptr) == -EDEADLK);
    ++reentered;
}

int main()
{
    alarm(12);
    GnssCallbackStruct callbacks {};
    callbacks.size = sizeof(callbacks);
    callbacks.gnssCallback.size = sizeof(callbacks.gnssCallback);
    callbacks.gnssCallback.gnssWorkingStatusUpdate = callback;
    assert(!enable(&callbacks));
#ifdef TEST_CLIENT
    assert(!pipe(report) && report[1] > WORKER_FD);
    static int events[6], count;
    callbacks.gnssCallback.gnssWorkingStatusUpdate = [](uint16_t *code) {
        assert(count < 6);
        events[count++] = *code;
    };
    callbacks.gnssCallback.satelliteStatusUpdate = [](GnssSatelliteStatus *info) {
        assert(count < 6 && info && info->size == sizeof(*info) && !info->satellitesNum);
        events[count++] = 0;
    };
    callbacks.gnssCallback.locationUpdate = [](GnssLocation *) { assert(false); };
    assert(!enable(&callbacks));
    const int errors[] = {1, 15, 17};
    for (int code : errors) {
        clientError = code;
        assert(start(1) == -EIO);
        assert(worker == -1 && channel == -1);
        checkResult(code == 1 ? 17 : code);
        // A failed HAL start still receives stop; forward its terminal statuses.
        if (code == 15) assert(count == 2 && events[0] == 2 && events[1] == 4);
        else assert(!count);
        count = 0;
        clientError = 0;
        assert(!start(1) && !stop(1));
        checkResult(0);
        const int expected[] = {3, 1, 0, 0, 2, 4};
        assert(count == 6 && !memcmp(events, expected, sizeof(events)));
        count = 0;
    }
    close(report[0]);
    close(report[1]);
    clientError = -1;
    callbacks.gnssCallback.gnssWorkingStatusUpdate = callback;
    assert(!enable(&callbacks));
#endif
    for (int round = 0; round < 8; ++round) {
        scenario = round % 2 ? UNEXPECTED_STOP : MALFORMED;
        assert(!start(1));
        assert(start(1) == -EBUSY);
        const pid_t pid = worker;
        int old;
        {
            Guard guard(&state);
            old = channel;
            Header trigger {ERROR_REPORT, 0};
            assert(send(channel, &trigger, sizeof(trigger), 0) == sizeof(trigger));
            while (!done) assert(!testWait(&changed, &state, nullptr));
            assert(!stopped && channel == -1);
        }
        // The child and socket must already be gone, without an explicit stop.
        assert(waitpid(pid, nullptr, WNOHANG) == -1 && errno == ECHILD);
        assert(fcntl(old, F_GETFD) == -1 && errno == EBADF);
        if (round % 2) assert(stop(1) == -EIO);
        scenario = NORMAL;
        assert(!start(1));
        assert(!stop(1));
        assert(!stop(1));
    }
    assert(reentered == 8 * 3);
    scenario = BAD_EXIT;
    assert(!start(1) && stop(1) == -EIO);
    scenario = STUCK;
    assert(!start(1) && disable() == -EIO);
    assert(worker == -1 && channel == -1);
    assert(start(1) == -EINVAL);
    assert(waitpid(-1, nullptr, WNOHANG) == -1 && errno == ECHILD);
}
