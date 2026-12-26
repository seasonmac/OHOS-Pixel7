// CP2A arm64 diagnostic. Isolated services and optional single preview request.
#include <android/log.h>
#include <dlfcn.h>
#include <errno.h>
#include <grp.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/system_properties.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#ifdef HWL_COMPILER
// DarwiNN looks up Android shared memory in RTLD_DEFAULT before dlopen.
static int (*shared_create)(const char *, size_t);
int ashmem_create_region(const char *name, size_t size)
{
    if (!shared_create) { errno = ENOSYS; return -1; }
    return shared_create(name, size);
}
#endif

typedef struct CameraProviderHwl *(*Create)(void);
static atomic_uint lines;

static void report(const struct __android_log_message *msg)
{
    if (msg->priority < ANDROID_LOG_INFO || atomic_fetch_add(&lines, 1) >= 40) return;
    fprintf(stderr, "android %d %.48s %.300s\n", msg->priority,
            msg->tag ? msg->tag : "", msg->message ? msg->message : "");
}

// Android libbase uses find/read_callback for EGL. Only this process
// receives the CP2A vendor.img ro.hardware.egl value. No property writes.
static const char egl_key[] = "ro.hardware.egl";
static const char egl_driver[] = "mali";
static const prop_info *const egl_info = (const prop_info *)egl_key;

const prop_info *__system_property_find(const char *name)
{
    if (!strcmp(name, egl_key)) return egl_info;
    __typeof__(&__system_property_find) next = dlsym(RTLD_NEXT, "__system_property_find");
    if (!next || next == __system_property_find) _exit(26);
    return next(name);
}

void __system_property_read_callback(const prop_info *prop,
    void (*callback)(void *, const char *, const char *, uint32_t), void *cookie)
{
    if (prop == egl_info) {
        fprintf(stderr, "hwl bionic ro.hardware.egl=mali\n");
        callback(cookie, egl_key, egl_driver, 4u << 24);
        return;
    }
    __typeof__(&__system_property_read_callback) next = dlsym(RTLD_NEXT, "__system_property_read_callback");
    if (!next || next == __system_property_read_callback) _exit(27);
    next(prop, callback, cookie);
}

// CP2A DarwiNN reads the platform through Bionic directly (0x224aa0).
// Match Lyric's boot-verified property. Leave all other libc values intact.
int __system_property_get(const char *key, char *out)
{
    if (!strcmp(key, egl_key)) return (int)strlcpy(out, egl_driver, PROP_VALUE_MAX);
    if (!strcmp(key, "ro.board.platform")) {
        fprintf(stderr, "hwl bionic ro.board.platform=gs201\n");
        return (int)strlcpy(out, "gs201", PROP_VALUE_MAX);
    }
    __typeof__(&__system_property_get) next = dlsym(RTLD_NEXT, "__system_property_get");
    if (!next || next == __system_property_get) _exit(25);
    return next(key, out);
}

// CP2A liblyric_base.so SystemPropertyProxy calls libcutils property_get.
// Values are local to this executable. No property service is started.
int property_get(const char *key, char *out, const char *fallback)
{
    static const struct { const char *name; const char *value; } props[] = {
        // The existing sensor host owns USF. Disable the optional spectral
        // path via Lyric's own flag (CP2A liblyric_hwl.so 0xb4a3d4).
        {"vendor.camera.debug.enable_spectral", "false"},
#ifdef HWL_CL_SEGMENTER
        {"persist.vendor.camera.segmenter.enable_dsp", "false"},
#endif
#ifdef HWL_SHIP_GRAPH
        {"persist.vendor.camera.segmenter.use_ship_graph", "true"},
#endif
#ifdef HWL_NO_RECTIFACE
        // Basic preview comparison without optional portrait processing.
        {"vendor.camera.debug.bypass_rectiface", "true"},
        {"vendor.camera.debug.bypass_segmentation", "true"},
        {"vendor.camera.debug.bypass_video_bokeh", "true"},
        {"persist.vendor.camera.segmenter.run_wakeup_inference", "false"},
#endif
        // Values checked in /proc/bootconfig before entering the chroot.
        {"ro.board.platform", "gs201"},
        {"ro.hardware", "panther"},
        {"ro.revision", "MP1.0"},
        {"ro.boot.hw.soc.rev", "2"},
        // CP2A.260705.006 system.img build.prop.
        {"ro.build.type", "user"},
        {"ro.build.flavor", "generic_system_google-user"},
        {"ro.build.version.incremental", "15641320"},
        {"ro.build.version.sdk", "37"},
        {"ro.build.version.codename", "REL"},
        // CP2A vendor.img build.prop and product aliases for this device.
        {"ro.product.device", "panther"},
        {"ro.product.vendor.device", "panther"},
        {"ro.product.model", "Pixel 7"},
        {"ro.product.manufacturer", "Google"},
        {"ro.soc.model", "GS201"},
        {"ro.vendor.build.type", "user"},
        {"ro.vendor.build.version.incremental", "15641320"},
        {"ro.vendor.build.fingerprint", "google/panther/panther:17/CP2A.260705.006/15641320:user/release-keys"},
    };
    for (size_t i = 0; i < sizeof(props) / sizeof(props[0]); ++i) {
        if (strcmp(key, props[i].name)) continue;
        fprintf(stderr, "hwl property %s=%s\n", key, props[i].value);
        return (int)strlcpy(out, props[i].value, PROP_VALUE_MAX);
    }
    int n = __system_property_get(key, out);
    if (!n && !strncmp(key, "ro.", 3) && atomic_fetch_add(&lines, 1) < 40)
        fprintf(stderr, "hwl missing %.100s\n", key);
    if (!n && fallback) {
        strlcpy(out, fallback, PROP_VALUE_MAX);
        n = (int)strlen(out);
    }
    return n;
}

static void abort_message(const char *reason)
{
    fprintf(stderr, "hwl abort %.600s\n", reason ? reason : "");
    _exit(8);
}

#ifdef WITH_LWIS
int lwis_check(int bind_nodes);
int private_mali(gid_t *group);
int private_janeiro(void);
int private_heaps(gid_t *group);
int private_binder(void);
int check_binder(void);
#endif

int capture_cmdline(void);
int enumerate_hwl(void *provider, void *expected_base);
int collect_factory_stack(void);
int start_factory_sampler(void);
int hwl_private_binder;
#ifdef HWL_KIT_STREAM
#if !defined(HWL_KIT_CP2A) || !defined(HWL_PREVIEW) || !defined(HWL_BRIDGE) || HWL_PREVIEW_COUNT != 120
#error "Streaming requires a CP2A CameraKit bridge with a 120-frame ceiling"
#endif
// The frame ceiling is not a reason to extend the host's wall clock budget.
#define HWL_TIMEOUT 120
#elif defined(HWL_PREVIEW_COUNT) && HWL_PREVIEW_COUNT == 8
// Two devices, up to three bounded repeat sequences, and HAL teardown.
#define HWL_TIMEOUT 120
#elif defined(HWL_COMPILER) || defined(HWL_BRIDGE)
#define HWL_TIMEOUT 45
#else
#define HWL_TIMEOUT 15
#endif

#ifdef HWL_CONFIGURE
#include <sys/prctl.h>
#include <signal.h>
#include <sys/wait.h>

// Only after chroot, UID drop and independent binderfs validation. Fork
// before loading libbinder or starting the camera and sampler threads.
static void private_power(void)
{
    int ready[2];
    if (pipe(ready)) _exit(59);
    pid_t parent = getpid(), child = fork();
    if (child < 0) _exit(60);
    if (!child) {
        close(ready[0]);
#ifdef HWL_KIT_CP2A
        // The power shim must not keep the preview control channel alive.
        if (close(198)) _exit(61);
#endif
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent) _exit(61);
        alarm(HWL_TIMEOUT + 1);
    } else {
        char byte;
        close(ready[1]);
        if (read(ready[0], &byte, 1) != 1 || byte != 'P') {
            int status;
            if (waitpid(child, &status, 0) == child) fprintf(stderr, "hwl power child status=%d\n", status);
            _exit(62);
        }
        close(ready[0]);
    }
    void *plugin = dlopen("/vendor/panther/hwl-allocator.so", RTLD_NOW | RTLD_LOCAL);
    if (!plugin) { fprintf(stderr, "hwl power load failed %s\n", dlerror()); _exit(46); }
    void (*init)(int) = dlsym(plugin, "camera_power_init");
    if (!init) _exit(47);
    init(child ? -1 : ready[1]);
    if (!child) _exit(63);
}
#endif

int main(int argc, char **argv)
{
    alarm(HWL_TIMEOUT);
    gid_t gid = 65534, groups[2] = {0};
#ifdef WITH_LWIS
    if (argc == 2 && !strcmp(argv[1], "--check-lwis")) _exit(lwis_check(0));
    int janeiro = argc == 2 && !strcmp(argv[1], "--janeiro");
    int mali = janeiro || (argc == 2 && !strcmp(argv[1], "--mali"));
    hwl_private_binder = mali || (argc == 2 && !strcmp(argv[1], "--binderfs"));
    if (argc != 2 || (!hwl_private_binder && strcmp(argv[1], "--lwis")) || lwis_check(1)) _exit(12);
    if (hwl_private_binder && private_binder()) {
        perror("private binderfs");
        _exit(13);
    }
    if (mali && private_mali(&groups[0])) {
        perror("private mali");
        _exit(21);
    }
    if (janeiro && (private_janeiro() || private_heaps(&groups[1]))) {
        perror("private Janeiro");
        _exit(24);
    }
    gid = 0;
#else
    (void)argv;
    if (argc != 1) _exit(2);
#endif
#ifdef HWL_KIT_CP2A
    pid_t kit_parent = getppid();
    if (kit_parent <= 1) _exit(65);
#endif
    if (groups[0] && capture_cmdline()) _exit(23);
    if (hwl_private_binder && collect_factory_stack()) _exit(16);
    if (chroot(".") || chdir("/") || setgroups(groups[1] ? 2 : !!groups[0], groups) || setgid(gid) || setuid(65534) ||
        getuid() != 65534 || getgid() != gid ||
        (gid && (!access("/dev", F_OK) || errno != ENOENT)) ||
        (!hwl_private_binder && (!access("/dev/binder", F_OK) || errno != ENOENT)) ||
        !access("/dev/hwbinder", F_OK) || errno != ENOENT ||
        !access("/dev/vndbinder", F_OK) || errno != ENOENT ||
        !access("/proc", F_OK) || errno != ENOENT) {
        perror("isolation");
        _exit(4);
    }
#ifdef WITH_LWIS
#ifdef HWL_KIT_CP2A
    // Linux clears PDEATHSIG on the credential change above.
    if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != kit_parent) _exit(65);
#endif
    if (hwl_private_binder && check_binder()) {
        perror("private binder check");
        _exit(14);
    }
#endif
    if (groups[1]) {
        if (access("/dev/dma_heap/system", R_OK | W_OK) ||
            access("/dev/dma_heap/system-uncached", R_OK | W_OK)) _exit(28);
        fprintf(stderr, "hwl heaps system=248:9 system-uncached=248:10\n");
    }
    if (groups[0]) {
        if (access("/dev/mali0", R_OK | W_OK) || access("/vendor/panther/libOpenCL.so", R_OK)) _exit(22);
        struct stat gpu;
        if (lstat("/dev/mali0", &gpu) || !S_ISCHR(gpu.st_mode)) _exit(22);
        fprintf(stderr, "hwl mali private=1 node=%u:%u access=rw\n",
            (unsigned)major(gpu.st_rdev), (unsigned)minor(gpu.st_rdev));
    }
#ifdef HWL_CONFIGURE
    if (!hwl_private_binder) _exit(64);
    private_power();
#endif
    __android_log_set_logger(report);
    __android_log_set_aborter(abort_message);
    __android_log_set_minimum_priority(ANDROID_LOG_INFO);
    fprintf(stderr, "hwl isolated uid=65534 binder=%s configs=%d\n",
            hwl_private_binder ? "private" : "absent",
            !access("/apex/com.google.pixel.camera.hal/etc/lib64/camera/panther_fallback_map.binarypb", R_OK));
#ifdef HWL_COMPILER
    void *memory = dlopen("/vendor/panther/libandroid.so", RTLD_NOW | RTLD_GLOBAL);
    if (!memory || !(shared_create = dlsym(memory, "ASharedMemory_create"))) _exit(85);
#endif
    void *lib = dlopen("liblyric_hwl.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "hwl dlopen failed %s\n", dlerror());
        _exit(5);
    }
    Create create = (Create)dlsym(lib, "CreateCameraProviderHwl");
    Dl_info info;
    if (!create || !dladdr((void *)create, &info) || !info.dli_fname ||
        strcmp(info.dli_fname, "/vendor/panther/liblyric_hwl.so")) _exit(6);
    // CameraProvider::CreateHwl at 0x305ec calls with no arguments
    // and takes ownership of the raw pointer returned in x0.
    fprintf(stderr, "hwl create begin\n");
    if (hwl_private_binder && start_factory_sampler()) _exit(17);
    void *provider = create();
    int created = provider != NULL;
    fprintf(stderr, "hwl create returned nonnull=%d\n", created);
    if (!provider) _exit(7);
    _exit(enumerate_hwl(provider, info.dli_fbase));
}
