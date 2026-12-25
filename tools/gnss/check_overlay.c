// Inspect only the candidate's dependencies and local HDI configuration.
// The real location_host and its mounts remain untouched.
#define _GNU_SOURCE
#include <sched.h>
#include <stdlib.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

int main(void)
{
    const char *target = "/vendor/lib64/vendorGnssAdapter.so";
    struct stat file, dir;
    if (geteuid() || stat(".", &dir) || dir.st_uid || (dir.st_mode & 077) ||
        lstat("vendorGnssAdapter.so", &file) || !S_ISREG(file.st_mode) ||
        lstat(target, &file) || !S_ISREG(file.st_mode)) return 10;
    if (unshare(CLONE_NEWNS | CLONE_NEWNET) ||
        mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        mount("vendorGnssAdapter.so", target, NULL, MS_BIND, NULL) ||
        mount(NULL, target, NULL, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NODEV | MS_NOSUID, NULL))
        return 11;
#ifdef SESSION_TEST
    const char *pkg = "/vendor/bin/panther_gnss";
    if (mount("tmpfs", "/vendor/bin", "tmpfs", MS_NODEV | MS_NOSUID, "mode=0755,size=1m") ||
        mkdir(pkg, 0700) || mount(".", pkg, NULL, MS_BIND, NULL) ||
        mount(NULL, pkg, NULL, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NODEV | MS_NOSUID, NULL))
        return 13;
    char *const args[] = {"sh", "./session.sh", NULL};
#else
    char *const args[] = {"sh", "-ec",
        "sh ./receiver check\n"
        "export LD_LIBRARY_PATH=$PWD\n"
        "./adapter-probe --check-loader\n"
        "exec ./gnss-hdi local", NULL};
#endif
    char *const env[] = {"PATH=/system/bin:/bin", NULL};
    execve("/bin/sh", args, env);
    return 12;
}
