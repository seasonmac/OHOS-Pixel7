// Observe only this private probe's path lookups. Forward unchanged to Bionic.
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static atomic_uint count;

static void trace(const char *op, const char *path, int failed)
{
    int saved = errno;
    if ((path && (strstr(path, "/egl") || strstr(path, "GLES") || strstr(path, "mali0") || (strstr(path, "/dev/gxp") || strstr(path, "edgetpu") || strstr(path, "/dma_heap/")) || !strcmp(op, "fopen"))) ||
        atomic_fetch_add(&count, 1) < 100)
        fprintf(stderr, "hwl path %s errno=%d %.180s\n", op, failed ? saved : 0, path ? path : "");
    errno = saved;
}

#define RESOLVE(name) \
    __typeof__(&name) next = (__typeof__(&name))dlsym(RTLD_NEXT, #name); \
    if (!next) _exit(9)

int watch_open(const char *, int, ...) __asm__("open");
int watch_open(const char *path, int flags, ...)
{
    int mode = 0;
    if ((flags & O_CREAT) || (flags & O_TMPFILE) == O_TMPFILE) {
        va_list args;
        va_start(args, flags);
        mode = va_arg(args, int);
        va_end(args);
    }
    int fd = openat(AT_FDCWD, path, flags, mode);
    if ((flags & O_ACCMODE) == O_RDONLY || (strstr(path, "/dev/gxp") || strstr(path, "edgetpu") || strstr(path, "/dma_heap/"))) trace("open", path, fd < 0);
    return fd;
}

int __open_2(const char *path, int flags)
{
    RESOLVE(__open_2);
    int fd = next(path, flags);
    if ((flags & O_ACCMODE) == O_RDONLY || (strstr(path, "/dev/gxp") || strstr(path, "edgetpu") || strstr(path, "/dma_heap/"))) trace("__open_2", path, fd < 0);
    return fd;
}

int access(const char *path, int mode)
{
    RESOLVE(access);
    int rc = next(path, mode);
    trace("access", path, rc != 0);
    return rc;
}

int stat(const char *path, struct stat *out)
{
    RESOLVE(stat);
    int rc = next(path, out);
    trace("stat", path, rc != 0);
    return rc;
}

DIR *opendir(const char *path)
{
    RESOLVE(opendir);
    DIR *dir = next(path);
    trace("opendir", path, !dir);
    return dir;
}

// Mali queries /proc/<tid>/cmdline during OpenCL setup. Preserve this
// process's own bytes only, before chroot. Never mount procfs or log argv.
static char self_cmdline[4096];
static size_t self_size;

int capture_cmdline(void)
{
    int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -1;
    ssize_t n = read(fd, self_cmdline, sizeof(self_cmdline));
    if (close(fd) || n <= 0 || (size_t)n == sizeof(self_cmdline)) return -1;
    self_size = (size_t)n;
    return 0;
}

static int own_command(const char *path)
{
    if (!self_size || strncmp(path, "/proc/", 6)) return 0;
    char process[64], thread[64];
    snprintf(process, sizeof(process), "/proc/%d/cmdline", getpid());
    snprintf(thread, sizeof(thread), "/proc/%d/cmdline", gettid());
    return !strcmp(path, "/proc/self/cmdline") || !strcmp(path, process) || !strcmp(path, thread);
}

static _Thread_local char failed_read[192];

FILE *fopen(const char *path, const char *mode)
{
    if (mode[0] == 'r' && !strchr(mode, '+') && own_command(path)) {
        FILE *view = fmemopen(self_cmdline, self_size, "r");
        if (view) fprintf(stderr, "hwl cmdline self=1 readonly=1\n");
        return view;
    }
    RESOLVE(fopen);
    FILE *fp = next(path, mode);
    if (mode[0] == 'r') {
        if (!fp) strlcpy(failed_read, path, sizeof(failed_read));
        if (!strstr(path, "/3a_tuning/")) trace("fopen", path, !fp);
    }
    return fp;
}

// Log the failing read site before passing through to the real libc.
// Never supply fabricated content or suppress the original FORTIFY failure.
char *watch_line(char *, int, FILE *) __asm__("fgets");
char *watch_line(char *out, int size, FILE *fp)
{
    if (!fp) {
        Dl_info caller = {0};
        void *pc = __builtin_return_address(0);
        if (dladdr(pc, &caller))
            fprintf(stderr, "hwl fgets null caller=%s+0x%lx last_failed_open=%.191s\n",
                caller.dli_fname, (unsigned long)pc - (unsigned long)caller.dli_fbase, failed_read);
    }
    RESOLVE(fgets);
    return next(out, size, fp);
}

// Private binderfs starts with no context manager or published services.
// Report unavailability rather than waiting indefinitely for an absent manager.
// Outside this mode retain the original optional IStats diagnostic.
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
typedef struct AIBinder AIBinder;
extern int hwl_private_binder;
#ifdef HWL_MAPPER
#include "hwl_mapper.h"
#endif

static int unavailable(const char *operation, const char *instance, void *pc)
{
    Dl_info caller = {0};
    dladdr(pc, &caller);
    const char *lib = caller.dli_fname ? caller.dli_fname : "?";
    int stats = instance && !strcmp(instance, "android.frameworks.stats.IStats/default") &&
        !strcmp(operation, "waitForService");
    int absent = hwl_private_binder || stats;
    fprintf(stderr, "hwl %s %.140s caller=%.120s action=%s\n", operation,
            instance ? instance : "?", lib, absent ? "unavailable" : "forward");
    return absent;
}

#define SERVICE(op, failure) \
    if (unavailable(#op, instance, __builtin_return_address(0))) return failure; \
    void *binder = dlopen("libbinder_ndk.so", RTLD_NOLOAD | RTLD_NOW); \
    if (!binder) _exit(10); \
    __typeof__(&AServiceManager_##op) next = dlsym(binder, "AServiceManager_" #op); \
    if (!next || next == AServiceManager_##op) _exit(11)

AIBinder *AServiceManager_waitForService(const char *instance)
{
#ifdef HWL_MAPPER
    if (allocator_name(instance)) return pixel_allocator(true);
#endif
#ifdef HWL_COMPILER
    if (hwl_private_binder && instance &&
        !strcmp(instance, "com.google.edgetpu.IEdgeTpuVendorService/default")) {
        void *lib = dlopen("/vendor/panther/hwl-compiler.so", RTLD_NOW | RTLD_LOCAL);
        if (!lib) { fprintf(stderr, "hwl compiler load failed %s\n", dlerror()); _exit(75); }
        AIBinder *(*compiler)(void) = dlsym(lib, "camera_compiler");
        AIBinder *value = compiler ? compiler() : NULL;
        if (!value) _exit(76);
        return value;
    }
#endif
#ifdef HWL_CONFIGURE
    if (hwl_private_binder && instance && !strcmp(instance, "android.hardware.power.IPower/default")) {
        void *lib = dlopen("/vendor/panther/hwl-allocator.so", RTLD_NOW | RTLD_LOCAL);
        if (!lib) { fprintf(stderr, "hwl power load failed %s\n", dlerror()); _exit(46); }
        AIBinder *(*power)(void) = dlsym(lib, "camera_power");
        AIBinder *value = power ? power() : NULL;
        if (!value) _exit(47);
        return value;
    }
#endif
    if (hwl_private_binder && instance &&
        !strcmp(instance, "android.frameworks.sensorservice.ISensorManager/default") &&
        !access("/vendor/panther/offline-sensor.so", R_OK)) {
        void *module = dlopen("/vendor/panther/offline-sensor.so", RTLD_NOW | RTLD_LOCAL);
        if (!module) { fprintf(stderr, "sensor load error %s\n", dlerror()); _exit(14); }
        __typeof__(&AServiceManager_waitForService) fn = dlsym(module, "AServiceManager_waitForService");
        if (!fn || fn == AServiceManager_waitForService) _exit(15);
        return fn(instance);
    }
    SERVICE(waitForService, NULL);
    return next(instance);
}

AIBinder *AServiceManager_getService(const char *instance)
{
#ifdef HWL_MAPPER
    if (allocator_name(instance)) return pixel_allocator(true);
#endif
    SERVICE(getService, NULL);
    return next(instance);
}

AIBinder *AServiceManager_checkService(const char *instance)
{
#ifdef HWL_MAPPER
    if (allocator_name(instance)) return pixel_allocator(true);
#endif
    SERVICE(checkService, NULL);
    return next(instance);
}

bool AServiceManager_isDeclared(const char *instance)
{
#ifdef HWL_MAPPER
    if (allocator_name(instance)) return pixel_allocator(false) != NULL;
#endif
    SERVICE(isDeclared, false);
    return next(instance);
}

int32_t AServiceManager_addService(AIBinder *service, const char *instance)
{
    SERVICE(addService, -EPIPE);
    return next(service, instance);
}
