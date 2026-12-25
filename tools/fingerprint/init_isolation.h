#pragma once
// Only the forked HAL client enters this namespace. The storage proxy retains
// its normal view of userdata and performs the original checkpoint checks.
#include <sys/resource.h>
#include <sys/syscall.h>

static int bind_init_file(const char *src, int device)
{
    char dst[PATH_MAX];
    struct stat st;
    int n = snprintf(dst, sizeof(dst), "/mnt%s", src);
    if (n <= 0 || (size_t)n >= sizeof(dst)) return -1;
    if (stat(src,&st)) return -1;
    if (device ? !S_ISCHR(st.st_mode) : !S_ISREG(st.st_mode)) return -1;
    int fd = open(dst, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0 || close(fd) || mount(src,dst,NULL,MS_BIND,NULL)) return -1;
    if (!device && mount(NULL,dst,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL))
        return -1;
    return 0;
}

static void run_isolated_client(int display_only)
{
    alarm(25);
    // A new tmpfs hides the parent's private persist mount. Expose no block
    // devices, user directories, Binder, input stream, procfs or writable sysfs.
    if (prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid() == 1 ||
        unshare(CLONE_NEWNS | CLONE_NEWNET) ||
        mount(NULL,"/",NULL,MS_REC|MS_PRIVATE,NULL) ||
        mount("tmpfs","/mnt","tmpfs",MS_NOSUID|MS_NOEXEC|MS_NODEV,"mode=0755,size=1m"))
        _exit(110);
    const char *dirs[] = {"/mnt/bin", "/mnt/dev", "/mnt/dev/dma_heap",
        "/mnt/sys", "/mnt/sys/devices", "/mnt/sys/devices/platform",
        "/mnt/sys/devices/platform/exynos-drm", "/mnt/sys/devices/platform/exynos-drm/primary-panel",
        "/mnt/sys/firmware", "/mnt/sys/firmware/devicetree", "/mnt/sys/firmware/devicetree/base",
        "/mnt/sys/firmware/devicetree/base/chosen", "/mnt/sys/firmware/devicetree/base/chosen/plat"};
    umask(0022);
    for (size_t i = 0; i < sizeof(dirs)/sizeof(*dirs); ++i)
        if (mkdir(dirs[i],0755)) _exit(111);
    if (mount(".","/mnt/bin",NULL,MS_BIND,NULL) ||
        mount(NULL,"/mnt/bin",NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NODEV|MS_NOSUID,NULL))
        _exit(112);
    if (bind_init_file("/dev/null",1)) _exit(113);
    if (!display_only && (bind_init_file("/dev/goodix_fp",1) ||
        bind_init_file("/dev/trusty-ipc-dev0",1) || bind_init_file("/dev/dma_heap/system",1)))
        _exit(113);
    // DevCdtInfo reads these five public 32-bit board descriptors. Never
    // bind the whole chosen/plat directory or expose manufacturing data.
    if (bind_init_file("/sys/firmware/devicetree/base/chosen/plat/platform",0) ||
        bind_init_file("/sys/firmware/devicetree/base/chosen/plat/product",0) ||
        bind_init_file("/sys/firmware/devicetree/base/chosen/plat/stage",0) ||
        bind_init_file("/sys/firmware/devicetree/base/chosen/plat/major",0) ||
        bind_init_file("/sys/firmware/devicetree/base/chosen/plat/minor",0) ||
        bind_init_file("/sys/devices/platform/exynos-drm/primary-panel/panel_name",0))
        _exit(114);
#ifdef PANTHER_PANEL
    if (!display_only || mkdir("/mnt/sys/class",0755) || mkdir("/mnt/sys/class/backlight",0755) ||
        mkdir("/mnt/sys/class/backlight/panel0-backlight",0755) ||
        bind_init_file("/sys/class/backlight/panel0-backlight/state",0) ||
        bind_init_file("/sys/class/backlight/panel0-backlight/hbm_mode",0) ||
        bind_init_file("/sys/devices/platform/exynos-drm/primary-panel/op_hz",0)) _exit(123);
#endif
    const struct rlimit fds = {256,256}, core = {0,0};
    if (setrlimit(RLIMIT_NOFILE,&fds) || setrlimit(RLIMIT_CORE,&core) ||
        chroot("/mnt") || chdir("/bin") || prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0))
        _exit(115);
    // Preserve only a status fd. Suppress vendor stdout/stderr, including
    // any internal diagnostics, before invoking even the Android linker.
    if (dup2(STDOUT_FILENO,3) != 3 || syscall(SYS_close_range,4u,~0u,0u))
        _exit(116);
    int nullfd = open("/dev/null",O_RDWR|O_CLOEXEC);
    if (nullfd < 4 || dup2(nullfd,0) < 0 || dup2(nullfd,1) < 0 ||
        dup2(nullfd,2) < 0 || close(nullfd)) _exit(117);
    gid_t extra[] = {0};
    if (setgroups(display_only ? 0 : 1,extra) || setgid(1000) || setuid(1000) ||
        prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid() == 1) _exit(118);
    char *const args[] = {"/bin/linker64", display_only ? "/bin/goodix-display" : "/bin/goodix-init", NULL};
    char *const env[] = {"LD_LIBRARY_PATH=/bin", display_only ? NULL : "LD_PRELOAD=/bin/absent-binder.so", NULL};
    execve(args[0],args,env);
    _exit(119);
}

static inline void run_isolated_init(void)
{
    run_isolated_client(0);
}
