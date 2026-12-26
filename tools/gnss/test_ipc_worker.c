// Host test only. Drive the real CP2A callback table with status headers
// and zero-length lists. No sensor, coordinates or satellite entries.
#define _GNU_SOURCE
#include <poll.h>
#include <assert.h>
#include <errno.h>
#include <unistd.h>

// Control the timeout boundary without waiting for, or extending, the
// authorized window. The first interrupted wait must use up its own time.
static int gate = -1, firstTimeout;
static int waitTest(struct pollfd *fds, nfds_t count, int timeout)
{
    if (gate < 0) return poll(fds, count, timeout);
    if (!firstTimeout) {
        firstTimeout = timeout;
        assert(timeout > 0 && timeout <= 60000);
        usleep(10000);
        errno = EINTR;
        return -1;
    }
    assert(timeout < firstTimeout);
    char go;
    assert(read(gate, &go, 1) == 1);
    return 0;
}
void expireClient(int fd) { gate = fd; }
#define poll waitTest
#define main gps_client_main
#include "gps_client.c"
#undef main
#include <assert.h>

static int failure, subscriptions, stops, cleanups;

static int initTest(Callbacks *callbacks)
{
    assert(callbacks == &cb);
    if (failure == 1) cb.status(NULL);
    return 0;
}
static int modeTest(int mode, int recurrence, uint32_t interval, uint32_t a, uint32_t b, bool c)
{
    assert(!mode && !recurrence && interval == 1000 && !a && !b && !c);
    return 0;
}
static int subscription(int id, const void *p, unsigned len)
{
    const char *cmd = subscriptions++ ? "REPORT_CTRL=SVSTATUS_CB_OFF\n" : "REPORT_CTRL=SVSTATUS_CB_ON\n";
    assert(id == 46 && len == strlen(cmd) && !memcmp(p, cmd, len));
    return 0;
}
static void notify(uint16_t code)
{
    struct { size_t size; uint16_t code; } h = {16, code};
    cb.status(&h);
}
static int startTest(void)
{
    assert(failure != 1);
    if (failure == 15) return -1;
    if (failure == 17) {
        cb.gnss_sv(NULL);
        return 0;
    }
    notify(3);
    notify(1);
    size_t empty[] = {800, 0};
    cb.gps_sv(empty);
    empty[0] = 2576;
    cb.gnss_sv(empty);
    return 0;
}
static int stopTest(void)
{
    ++stops;
    notify(2);
    notify(4);
    return 0;
}
static void cleanupTest(void) { ++cleanups; }

int exerciseClient(int error, int report)
{
    ipc = true;
    broker = error < 0;
    failure = broker ? 0 : error;
    Api api = {.size=112, .init=initTest, .start=startTest, .stop=stopTest,
               .cleanup=cleanupTest, .mode=modeTest};
    int result = session(&api, subscription, 0);
    // Verify the exact result separately from the adapter's generic -EIO.
    if (subscriptions != (error == 1 ? 0 : 2) || stops != (error != 1) || cleanups != 1)
        return 99;
    assert(write(report, &result, sizeof(result)) == sizeof(result));
    if (result) control(ERROR_REPORT, result);
    return result;
}
