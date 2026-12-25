// Give the broker its expected install path without changing /vendor/bin for
// init or HDF. It must share the network namespace of location_host.
#define _GNU_SOURCE
#include <sched.h>
#include <linux/capability.h>
#include <sys/prctl.h>
#include <errno.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>

// Pin the chipset namespace and root across the location_host restart.
// Only these two regular files may be mounted. Refuse a different owner
// on cleanup. The shell, HDC and service_control stay in their original ns.
static const char *libs[] = {"vendorGnssAdapter.so", "libgnss_interface_service_2.0.z.so"};

static int pin(const char *pid, char *mode)
{
    char path[80], name[32] = {0};
    if (!*pid || strlen(pid) > 10 || strspn(pid, "0123456789") != strlen(pid)) return 20;
    snprintf(path, sizeof(path), "/proc/%s/comm", pid);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0 || read(fd, name, sizeof(name)) != 14 || strcmp(name, "location_host\n")) return 21;
    close(fd);
    snprintf(path, sizeof(path), "/proc/%s/ns/mnt", pid);
    fd = open(path, O_RDONLY);
    if (fd < 0 || dup2(fd, 7) != 7) return 22;
    snprintf(path, sizeof(path), "/proc/%s/root", pid);
    fd = open(path, O_DIRECTORY | O_RDONLY);
    if (fd < 0 || dup2(fd, 8) != 8) return 23;
    execl("/bin/sh", "sh", "./trial-device.sh", mode, (char *)NULL);
    return 24;
}

static int overlay(const char *op, unsigned i)
{
    struct stat ns, init, src, dst;
    char cwd[PATH_MAX], path[128];
    snprintf(path, sizeof(path), "/vendor/lib64/%s", libs[i]);
    if (fstat(7, &ns) || stat("/proc/1/ns/mnt", &init) || init.st_ino == ns.st_ino ||
        !getcwd(cwd, sizeof(cwd)) || setns(7, CLONE_NEWNS) || fchdir(8) || chroot(".") ||
        chdir(cwd) || lstat(libs[i], &src) || !S_ISREG(src.st_mode) || src.st_uid ||
        (src.st_mode & 0777) != 0644 || lstat(path, &dst) || !S_ISREG(dst.st_mode)) return 25;
    int same = src.st_dev == dst.st_dev && src.st_ino == dst.st_ino;
    if (!strcmp(op, "bind") && !same && dst.st_dev != src.st_dev)
        return mount(libs[i], path, NULL, MS_BIND, NULL) ? 26 : 0;
    if (!strcmp(op, "release") && same) return umount(path) ? 27 : 0;
    return 28;
}

int main(int argc, char **argv)
{
    struct stat dir;
    const char *pkg = "/vendor/bin/panther_gnss";
    if (geteuid() || stat(".", &dir) || dir.st_uid || (dir.st_mode & 077)) return 10;
    if (argc == 4 && !strcmp(argv[1], "pin")) return pin(argv[2], argv[3]);
    if (argc == 3 && (!strcmp(argv[2], "0") || !strcmp(argv[2], "1")))
        return overlay(argv[1], argv[2][0] - '0');
    int old = argc == 2 && !strcmp(argv[1], "legacy-check");
    int check = old || (argc == 2 && !strcmp(argv[1], "managed-check"));
    if (argc != 1 && !check) return 12;
    close(7);
    close(8);
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        mount("tmpfs", "/vendor/bin", "tmpfs", MS_NODEV | MS_NOSUID, "mode=0755,size=1m") ||
        mkdir(pkg, 0700) || mount(".", pkg, NULL, MS_BIND, NULL) ||
        mount(NULL, pkg, NULL, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NODEV | MS_NOSUID, NULL))
        return 11;
    for (int i = 0; i < 2; i++) {
        char path[128];
        snprintf(path, sizeof(path), "/vendor/lib64/%s", libs[i]);
        if (mount(libs[i], path, NULL, MS_BIND, NULL)) return 14;
    }
    // Only this private process and its children lose capabilities. Bound
    // root across exec to the same set as the proposed init service.
    for (int cap = 0; cap < 64; cap++) {
        if (prctl(PR_CAPBSET_READ, cap, 0, 0, 0) < 0) {
            if (errno == EINVAL && cap > CAP_BLOCK_SUSPEND) break;
            return 15;
        }
        if (cap == CAP_SYS_ADMIN || (!old && (cap == CAP_DAC_OVERRIDE || cap == CAP_BLOCK_SUSPEND)))
            continue;
        if (prctl(PR_CAPBSET_DROP, cap, 0, 0, 0)) return 16;
    }
    if (chdir("/")) return 17;
    char *const env[] = {"PATH=/system/bin:/bin", NULL};
    char *const args[] = {"sh", "-ec",
        check ? "grep ^CapEff /proc/self/status; test -w /data/local/tmp && echo work_writable=1 || echo work_writable=0; "
            "test -w /sys/power/wake_lock && echo wake_writable=1 || echo wake_writable=0; "
            "sh /vendor/bin/panther_gnss/receiver check; test -w /data/local/tmp" :
            "sh /vendor/bin/panther_gnss/receiver check; exec /vendor/bin/panther_gnss/broker --multi", NULL};
    execve("/bin/sh", args, env);
    return 12;
}
