// Keep all Binder libraries out of the process until the last fork completed.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

#define SERVICE "/vendor/lib64/libfingerprint_auth_interface_service_2.0.z.so"
#ifdef PANTHER_UID_HOST
#define SOURCE "./panther-host.so"
#define OWNER_GROUP 1115
#define FILE_GROUP 1115
#define FILE_MODE 0550
#define INVOKE handoff
#else
#define SOURCE "./panther-service.so"
#define OWNER_GROUP 1000
#define FILE_GROUP 0
#define FILE_MODE 0700
#define INVOKE run
#endif
#define DISPATCH "./panther-dispatch.so"
typedef unsigned (*Stage)(void);

static int private_file(const char *path)
{
    struct stat st;
    return !lstat(path, &st) && S_ISREG(st.st_mode) && !st.st_uid && st.st_gid == FILE_GROUP &&
        (st.st_mode & 07777) == FILE_MODE && st.st_nlink == 1;
}

static int same(const char *a, const char *b)
{
    struct stat x, y;
    return !stat(a, &x) && !stat(b, &y) && x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}

static void *resolve(void *handle, const char *symbol, const char *path)
{
    Dl_info info = {0};
    void *p = dlsym(handle, symbol);
    return p && dladdr(p, &info) && info.dli_fname && same(info.dli_fname, path) ? p : NULL;
}

static int run(void)
{
    if (!same(SERVICE, SOURCE)) return 14;
    void *svc = dlopen(SERVICE, RTLD_NOW | RTLD_LOCAL);
    if (!svc) { puts(dlerror()); return 15; }
    int (*prepare)(void) = resolve(svc, "PreparePantherSensor", SOURCE);
    Stage stage = resolve(svc, "PantherSensorStage", SOURCE);
    if (!prepare || !stage || !resolve(svc, "FingerprintAuthInterfaceImplGetInstance", SOURCE)) return 16;
    int type = prepare();
    printf("hal_display_type=%d\n", type);
    if (type <= 0 || stage() != 1) return 17;
    void *runner = dlopen(DISPATCH, RTLD_NOW | RTLD_LOCAL);
    if (!runner) { puts(dlerror()); return 18; }
    int (*dispatch)(Stage) = resolve(runner, "DispatchPantherProperty", DISPATCH);
    if (!dispatch || !same(SERVICE, SOURCE)) return 19;
    return dispatch(stage);
}

#ifdef PANTHER_UID_HOST
#include "host_process.h"
#endif

int main(int argc, char **argv)
{
    setbuf(stdout, NULL);
    if (argc != 2 || strcmp(argv[1], "bind") || geteuid() ||
        getenv("LD_LIBRARY_PATH") || getenv("LD_PRELOAD")) return 2;
    struct stat st;
    if (stat(".", &st) || st.st_uid || st.st_gid != OWNER_GROUP || (st.st_mode & 07777) != 0750 ||
        !private_file(SOURCE) || !private_file(DISPATCH) || lstat(SERVICE, &st) ||
        !S_ISREG(st.st_mode) || same(SERVICE, SOURCE)) return 10;
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL)) return 11;
    if (mount(SOURCE, SERVICE, NULL, MS_BIND, NULL)) return 12;
    int rc = mount(NULL, SERVICE, NULL, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV, NULL)
        ? 13 : INVOKE();
    if (umount2(SERVICE, MNT_DETACH) || same(SERVICE, SOURCE)) return 40;
    printf("private_mount_released=1 rc=%d\n", rc);
    if (!rc) puts("FP_BIND_PROPERTY_OK");
    return rc;
}
