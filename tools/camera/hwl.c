// CP2A arm64 diagnostic. Never register a service or open a stream.
#include <android/log.h>
#include <dlfcn.h>
#include <errno.h>
#include <grp.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/system_properties.h>
#include <unistd.h>

typedef struct CameraProviderHwl *(*Create)(void);
static atomic_uint lines;

static void report(const struct __android_log_message *msg)
{
    if (msg->priority < ANDROID_LOG_INFO || atomic_fetch_add(&lines, 1) >= 40) return;
    fprintf(stderr, "android %d %.48s %.300s\n", msg->priority,
            msg->tag ? msg->tag : "", msg->message ? msg->message : "");
}

// CP2A liblyric_base.so SystemPropertyProxy calls libcutils property_get.
// Values are local to this executable. No property service is started.
int property_get(const char *key, char *out, const char *fallback)
{
    static const struct { const char *name; const char *value; } props[] = {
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
int private_binder(void);
int check_binder(void);
#endif

int hwl_private_binder;

int main(int argc, char **argv)
{
    alarm(15);
    gid_t gid = 65534;
#ifdef WITH_LWIS
    if (argc == 2 && !strcmp(argv[1], "--check-lwis")) _exit(lwis_check(0));
    hwl_private_binder = argc == 2 && !strcmp(argv[1], "--binderfs");
    if (argc != 2 || (!hwl_private_binder && strcmp(argv[1], "--lwis")) || lwis_check(1)) _exit(12);
    if (hwl_private_binder && private_binder()) {
        perror("private binderfs");
        _exit(13);
    }
    gid = 0;
#else
    (void)argv;
    if (argc != 1) _exit(2);
#endif
    if (chroot(".") || chdir("/") || setgroups(0, NULL) || setgid(gid) || setuid(65534) ||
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
    if (hwl_private_binder && check_binder()) {
        perror("private binder check");
        _exit(14);
    }
#endif
    __android_log_set_logger(report);
    __android_log_set_aborter(abort_message);
    __android_log_set_minimum_priority(ANDROID_LOG_INFO);
    fprintf(stderr, "hwl isolated uid=65534 binder=%s configs=%d\n",
            hwl_private_binder ? "private" : "absent",
            !access("/apex/com.google.pixel.camera.hal/etc/lib64/camera/panther_fallback_map.binarypb", R_OK));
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
    int created = create() != NULL;
    fprintf(stderr, "hwl create returned nonnull=%d\n", created);
    // End this private process instead of invoking unverified vtable slots.
    _exit(created ? 0 : 7);
}
