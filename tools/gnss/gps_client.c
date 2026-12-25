// Short, isolated offline CP2A diagnostic. Caller pins gps.default.so by hash.
// Read only callback headers. Never copy or print location, SV arrays or NMEA.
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
    int64_t start, first_sv, first_fix;
} s = {.first_sv=-1, .first_fix=-1};

static int64_t ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void event(const void *p, size_t expected)
{
    pthread_mutex_lock(&lock);
    size_t bytes = 0;
    if (p) memcpy(&bytes, p, sizeof(bytes));
    if (bytes != expected) s.bad++;
    else if (!s.active) s.late++;
    else if (expected == 112) {
        uint16_t flags;
        memcpy(&flags, (const char *)p + 8, sizeof(flags));
        s.locations++;
        if ((flags & 1) && !s.fixes++) s.first_fix = ms() - s.start;
    } else {
        int count;
        memcpy(&count, (const char *)p + 8, sizeof(count));
        if (count < 0 || count > (expected == 800 ? 32 : 64)) s.bad++;
        else {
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
static void status(const void *p) {
    (void)p;
    pthread_mutex_lock(&lock);
    s.status++;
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

static int session(const Api *api, unsigned seconds)
{
    if (!api || api->size != sizeof(*api) || !api->init || !api->start ||
        !api->mode || !api->stop || !api->cleanup) return 12;
    int rc = api->init(&cb);
    dprintf(output, "init=%d\n", rc);
    if (rc) return 13;
    // Standalone, periodic, 1 second. No time, location or assistance injection.
    rc = api->mode(0, 0, 1000, 0, 0, false);
    dprintf(output, "mode=%d\n", rc);
    if (rc) { api->cleanup(); return 14; }
    pthread_mutex_lock(&lock);
    s.start = ms();
    s.active = true;
    pthread_mutex_unlock(&lock);
    rc = api->start();
    dprintf(output, "start=%d\n", rc);
    if (!rc) sleep(seconds);
    pthread_mutex_lock(&lock);
    s.active = false;
    int64_t elapsed = ms() - s.start;
    pthread_mutex_unlock(&lock);
    int stop = api->stop();
    dprintf(output, "stop=%d\n", stop);
    api->cleanup();
    pthread_mutex_lock(&lock);
    dprintf(output, "cleanup=1 elapsed_ms=%lld threads=%d status=%d sv_reports=%d peak_sv=%d "
            "first_sv_ms=%lld location_reports=%d valid=%d first_fix_ms=%lld "
            "abi_errors=%d outside_session=%d\n", (long long)elapsed, s.threads, s.status,
            s.reports, s.peak, (long long)s.first_sv, s.locations, s.fixes > 0,
            (long long)s.first_fix, s.bad, s.late);
    int result = rc ? 15 : stop ? 16 : s.bad ? 17 : s.fixes ? 0 : s.peak ? 18 : 19;
    pthread_mutex_unlock(&lock);
    return result;
}

int main(int argc, char **argv)
{
    if (argc != 3 || argv[1][0] != '/') return 2;
    char *end;
    long seconds = strtol(argv[2], &end, 10);
    if (*end || seconds < 1 || seconds > 60) return 2;
    // Discard all vendor log output, including constructor and destructor logs.
    struct rlimit limit = {0,0};
    output = fcntl(1, F_DUPFD_CLOEXEC, 3);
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
    _exit(session(api, (unsigned)seconds));
}
