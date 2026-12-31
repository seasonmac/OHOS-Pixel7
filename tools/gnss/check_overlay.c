// Inspect only the candidate's dependencies and local HDI configuration.
// The real location_host and its mounts remain untouched.
#define _GNU_SOURCE
#include <sched.h>
#include <stdlib.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef SESSION_TEST
#include "hdi/binder_pair.h"
int main(int argc, char **argv)
{
    if (argc == 2 && (!strcmp(argv[1], "binder-check") || !strcmp(argv[1], "binder-session") ||
        !strcmp(argv[1], "binder-death") || !strcmp(argv[1], "binder-stale")))
        return pair(argv[1]);
    if (argc != 1 && (argc != 3 || strcmp(argv[1], "run"))) return 15;
#else
int main(void)
{
#endif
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
    const char *service = "/vendor/lib64/libgnss_interface_service_2.0.z.so";
    const char *source = "libgnss_interface_service_2.0.z.so";
    if (!lstat(source, &file) && (!S_ISREG(file.st_mode) ||
        mount(source, service, NULL, MS_BIND, NULL) ||
        mount(NULL, service, NULL, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NODEV | MS_NOSUID, NULL)))
        return 16;
#ifdef SESSION_TEST
    const char *pkg = "/vendor/bin/panther_gnss";
    if (mount("tmpfs", "/vendor/bin", "tmpfs", MS_NODEV | MS_NOSUID, "mode=0755,size=1m") ||
        mkdir(pkg, 0700) || mount(".", pkg, NULL, MS_BIND, NULL) ||
        mount(NULL, pkg, NULL, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NODEV | MS_NOSUID, NULL))
        return 13;
    char *const args[] = {"sh", "./session.sh", argc == 3 ? argv[2] : "session", NULL};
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
