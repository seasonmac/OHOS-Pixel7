// Only the two diagnostic processes see this fresh Binder context.
#include <fcntl.h>
#include <linux/android/binderfs.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include <string.h>

static int pair(const char *mode)
{
    const char *node = "/vendor/bin/ipc/gnss-test";
    const char *target = "/dev/binderfs/binder";
    struct stat old, current, link;
    if (geteuid() || stat(target, &old) || !S_ISCHR(old.st_mode) ||
        unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        mkdir("/vendor/bin/ipc", 0700) || mount("binder", "/vendor/bin/ipc", "binder", MS_NOSUID | MS_NOEXEC, NULL)) return 41;
    struct binderfs_device d = {.name = "gnss-test"};
    int fd = open("/vendor/bin/ipc/binder-control", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0 || ioctl(fd, BINDER_CTL_ADD, &d) || close(fd) ||
        lstat(node, &current) || !S_ISCHR(current.st_mode) || current.st_rdev == old.st_rdev ||
        current.st_rdev != makedev(d.major, d.minor) ||
        mount(node, target, NULL, MS_BIND, NULL) || stat("/dev/binder", &link) ||
        link.st_rdev != current.st_rdev || chmod(node, 0666)) return 42;
    char *const env[] = {"PATH=/system/bin:/bin", NULL};
    char *const args[] = {"sh", "./pair.sh", (char *)mode, NULL};
    execve("/bin/sh", args, env);
    return 43;
}
