// Short, isolated offline CP2A diagnostic. Caller pins gps.default.so by hash.
// Standalone mode reads only headers. Private IPC mode relays real HDI data without logging it.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#include "client_ipc.h"
#include "broker_ipc.h"
#ifdef __ANDROID__
#include <android/log.h>
static void quiet(const struct __android_log_message *m) { (void)m; }
#endif

typedef void (*Entry)(void *);
typedef struct {
    size_t size;
    void (*location)(const void *);
    void (*status)(const void *);
    void (*gps_sv)(const void *);
    void (*nmea)(int64_t, const char *, int);
    void (*caps)(uint32_t);
    void (*acquire)(void), (*release)(void);
    pthread_t (*thread)(const char *, Entry, void *);
    void (*utc)(void);
    void (*info)(const void *);
    void (*gnss_sv)(const void *);
    void (*request)(bool, bool);
    void (*visibility)(const void *);
    bool (*emergency)(void);
    void (*antenna)(int, const void *);
    void (*power)(const void *);
    void (*signals)(int, const void *);
} Callbacks;
typedef struct {
    size_t size;
    int (*init)(Callbacks *);
    int (*start)(void), (*stop)(void);
    void (*cleanup)(void);
    uintptr_t unused[3];
    int (*mode)(int, int, uint32_t, uint32_t, uint32_t, bool);
    uintptr_t rest[5];
} Api;

_Static_assert(sizeof(Api) == 112 && offsetof(Api, mode) == 64, "CP2A HAL");
_Static_assert(sizeof(Callbacks) == 144 && offsetof(Callbacks, thread) == 64 &&
               offsetof(Callbacks, gnss_sv) == 88, "CP2A callbacks");

static int output = 1;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static struct {
    bool active;
    int bad, reports, peak, fixes, locations, late, status, threads;
    int64_t start, first_sv, first_fix, init_ms;
} s = {.first_sv=-1, .first_fix=-1};

static int64_t ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

// Called with lock held. Keep the write side open for the final error packet.
// Wake a worker already waiting for STOP so it can unsubscribe and stop the HAL.
static void badCallback(void)
{
    if (++s.bad == 1 && ipc) shutdown(WORKER_FD, SHUT_RD);
}

static void event(const void *p, size_t expected)
{
    pthread_mutex_lock(&lock);
    size_t bytes = 0;
    if (p) memcpy(&bytes, p, sizeof(bytes));
    if (bytes != expected) badCallback();
    else if (!s.active || (ipc && s.bad)) s.late++;
    else if (expected == 112) {
        uint16_t flags;
        memcpy(&flags, (const char *)p + 8, sizeof(flags));
        s.locations++;
        if (ipc && (flags & 1)) publishFix(p, flags);
        if ((flags & 1) && !s.fixes++) s.first_fix = ms() - s.start;
    } else {
        int count;
        memcpy(&count, (const char *)p + 8, sizeof(count));
        if (count < 0 || count > (expected == 800 ? 32 : 64)) badCallback();
        else {
            if (ipc && !publishSatellites(p, count, expected == 800)) badCallback();
            s.reports++;
            if (count > s.peak) s.peak = count;
            if (count && s.first_sv < 0) s.first_sv = ms() - s.start;
        }
    }
    pthread_mutex_unlock(&lock);
}
static void location(const void *p) { event(p, 112); }
static void gps_sv(const void *p) { event(p, 800); }
static void gnss_sv(const void *p) { event(p, 2576); }
// CP2A UpdateGpsStatus(uint16_t) writes size=16 and the status at +8.
static void status(const void *p)
{
    size_t bytes = 0;
    uint16_t code = 0;
    if (p) memcpy(&bytes, p, sizeof(bytes));
    if (bytes == 16) memcpy(&code, (const char *)p + 8, sizeof(code));
    pthread_mutex_lock(&lock);
    if (bytes != 16 || code > 4) badCallback();
    else {
        s.status++;
        if (code && !s.bad) control(STATUS, code);
        dprintf(output, "gps_status=%u since_init_ms=%lld\n",
                (unsigned)code, (long long)(ms() - s.init_ms));
    }
    pthread_mutex_unlock(&lock);
}

struct Task { Entry entry; void *arg; };
static void *run_thread(void *ptr)
{
    struct Task task = *(struct Task *)ptr;
    free(ptr);
    task.entry(task.arg);
    return NULL;
}
static pthread_t spawn(const char *name, Entry entry, void *arg)
{
    (void)name;
    pthread_t tid = 0;
    struct Task *task = malloc(sizeof(*task));
    if (!task) return 0;
    *task = (struct Task){entry, arg};
    if (!entry || pthread_create(&tid, NULL, run_thread, task)) {
        free(task);
        return 0;
    }
    pthread_mutex_lock(&lock);
    s.threads++;
    pthread_mutex_unlock(&lock);
    return tid;
}
static void ignore(void) {}
static void opaque(const void *p) { (void)p; }
static void array(int n, const void *p) { (void)n; (void)p; }
static void nmea(int64_t t, const char *p, int n) { (void)t; (void)p; (void)n; }
static void caps(uint32_t c) { (void)c; }
static void request(bool a, bool b) { (void)a; (void)b; }
static bool emergency(void) { return false; }
static Callbacks cb = {
    sizeof(cb), location, status, gps_sv, nmea, caps, ignore, ignore, spawn, ignore,
    opaque, gnss_sv, request, opaque, emergency, array, opaque, array
};

// CP2A LibGpsSetGnssConfiguration sends extension 46. The GPS daemon
// handles REPORT_CTRL independently of its start/stop navigation commands.
typedef int (*Extension)(int, const void *, unsigned);
static int subscribe(Extension send, bool enabled)
{
    const char *cmd = enabled ? "REPORT_CTRL=SVSTATUS_CB_ON\n" : "REPORT_CTRL=SVSTATUS_CB_OFF\n";
    int rc = send(46, cmd, (unsigned)strlen(cmd));
    dprintf(output, "sv_%s_rc=%d\n", enabled ? "on" : "off", rc);
    return rc;
}

static int session(const Api *api, Extension send, unsigned seconds)
{
    if (!send || !api || api->size != sizeof(*api) || !api->init || !api->start ||
        !api->mode || !api->stop || !api->cleanup) return 12;
    s.init_ms = ms();
    int rc = api->init(&cb);
    dprintf(output, "init=%d\n", rc);
    if (rc) return 13;
    pthread_mutex_lock(&lock);
    const bool invalidInit = ipc && s.bad;
    pthread_mutex_unlock(&lock);
    if (invalidInit) { api->cleanup(); return 17; }
    // Standalone, periodic. No time, location or assistance injection.
    rc = api->mode(0, 0, intervalMs, 0, 0, false);
    dprintf(output, "mode=%d\n", rc);
    if (rc) { api->cleanup(); return 14; }
    if (subscribe(send, true)) { api->cleanup(); return 20; }
    pthread_mutex_lock(&lock);
    s.start = ms();
    const bool canStart = !ipc || (!s.bad && !channelFailed);
    s.active = canStart;
    pthread_mutex_unlock(&lock);
    if (!canStart) {
        subscribe(send, false);
        api->cleanup();
        return channelFailed ? 22 : 17;
    }
    rc = api->start();
    dprintf(output, "start=%d\n", rc);
    enum StopReason reason = TRANSPORT_FAILED;
    if (!rc && ipc) {
        pthread_mutex_lock(&lock);
        const bool ready = !s.bad && !channelFailed;
        if (ready) control(READY, 0);
        pthread_mutex_unlock(&lock);
        if (ready && !channelFailed) reason = awaitStop(s.start);
    } else if (!rc) sleep(seconds);
    pthread_mutex_lock(&lock);
    s.active = false;
    int64_t elapsed = ms() - s.start;
    pthread_mutex_unlock(&lock);
    int off = subscribe(send, false);
    int stop = api->stop();
    dprintf(output, "stop=%d\n", stop);
    api->cleanup();
    pthread_mutex_lock(&lock);
    dprintf(output, "cleanup=1 elapsed_ms=%lld threads=%d status=%d sv_reports=%d peak_sv=%d "
            "first_sv_ms=%lld location_reports=%d valid=%d first_fix_ms=%lld "
            "abi_errors=%d outside_session=%d\n", (long long)elapsed, s.threads, s.status,
            s.reports, s.peak, (long long)s.first_sv, s.locations, s.fixes > 0,
            (long long)s.first_fix, s.bad, s.late);
    int result = rc ? 15 : stop ? 16 : off ? 21 : s.bad ? 17 : s.fixes ? 0 : s.peak ? 18 : 19;
    if (ipc) {
        // No STOP is expected after a failed start or a rejected callback.
        // Preserve those errors rather than overwriting them with a timeout.
        if (!result || result == 18 || result == 19) {
            if (reason == BROKER_LIMIT) control(LIMIT_REACHED, 0);
            result = reason != TRANSPORT_FAILED && !channelFailed ? 0 : 22; // IPC transport only
        }
        if (!result && !broker) control(STOPPED, 0);
    }
    pthread_mutex_unlock(&lock);
    return result;
}

int main(int argc, char **argv)
{
    broker = argc == 4 && !strcmp(argv[2], "--broker-ipc");
    ipc = broker || (argc == 4 && !strcmp(argv[2], "--ipc"));
    if ((!ipc && argc != 3) || argv[1][0] != '/') return 2;
    char *end;
    long value = strtol(argv[ipc ? 3 : 2], &end, 10);
    if (*end || value < 1 || value > (ipc ? 60000 : 60)) return 2;
    if (ipc) {
        int type = 0;
        socklen_t len = sizeof(type);
        if (getsockopt(WORKER_FD, SOL_SOCKET, SO_TYPE, &type, &len) || type != SOCK_SEQPACKET)
            return 3;
        if (broker && !brokerPeer(WORKER_FD, LOCATION_UID)) return 3;
        intervalMs = (uint32_t)value;
    }
    // Discard all vendor log output, including constructor and destructor logs.
    struct rlimit limit = {0,0};
    if (!ipc) output = fcntl(1, F_DUPFD_CLOEXEC, 3);
    int nullfd = open("/dev/null", O_WRONLY);
    if (output < 0 || nullfd < 0 || dup2(nullfd, 1) < 0 || dup2(nullfd, 2) < 0 ||
        setrlimit(RLIMIT_CORE, &limit)) return 3;
    close(nullfd);
#ifdef __ANDROID__
    __android_log_set_logger(quiet);
#endif
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) return 10;
    void *getter = dlsym(lib, "gps_get_hardware_interface");
    Dl_info info;
    if (!getter || !dladdr(getter, &info)) return 11;
    uintptr_t base = (uintptr_t)info.dli_fbase;
    if ((uintptr_t)getter != base + 0x289e8) return 11;
    const Api *api = ((const Api *(*)(void))getter)();
    if ((uintptr_t)api != base + 0x3cca8 || (uintptr_t)api->init != base + 0x28ccc ||
        (uintptr_t)api->start != base + 0x28d54 || (uintptr_t)api->stop != base + 0x28d94 ||
        (uintptr_t)api->cleanup != base + 0x29088 || (uintptr_t)api->mode != base + 0x29ac8)
        return 12;
    Extension send = (Extension)dlsym(lib, "_Z23SendGpsExtensionMessageiPKvj");
    if ((uintptr_t)send != base + 0x271fc) return 12;
    if (broker) {
        struct pollfd e = {WORKER_FD, POLLIN, 0};
        if (poll(&e, 1, 0) != 0) _exit(22); // disconnected or already cancelled
    }
    int result = session(api, send, ipc ? 0 : (unsigned)value);
    if (ipc && !broker && result) control(ERROR_REPORT, result);
    _exit(result);
}
