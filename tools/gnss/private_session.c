// Only run the bounded test in new mount and network namespaces.
#define _GNU_SOURCE
#include "broker_ipc.h"
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

int main(void)
{
    const char *adapter = getenv("adapter");
    const int broker = adapter && !strcmp(adapter, "2");
    char root[PATH_MAX];
    struct stat st;
    if (!getcwd(root, sizeof(root)) || stat(root, &st) || st.st_uid || (st.st_mode & 077) ||
        geteuid() || strchr(root, ':')) return 4;
    if (broker) {
        struct pollfd request = {BROKER_FD, POLLIN, 0};
        if (!brokerPeer(BROKER_FD, LOCATION_UID) || poll(&request, 1, 0) != 0) return 5;
    }
    if (unshare(CLONE_NEWNS | CLONE_NEWNET) ||
        mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        mount("tmpfs", "/data/vendor", "tmpfs", MS_NOSUID|MS_NODEV|MS_NOEXEC, "mode=0700,size=16m") ||
        mkdir("/data/vendor/gps", 0700) ||
        mount("tmpfs", "/vendor/etc", "tmpfs", MS_NOSUID|MS_NODEV|MS_NOEXEC, "mode=0755,size=2m") ||
        mkdir("/vendor/etc/gnss", 0755)) {
        perror("isolation");
        return 2;
    }
    // Only the legacy direct probe execs a fixed /vendor/bin path. Broker
    // sessions run gps-client from the private cwd and keep vendor/bin intact.
    if (adapter && !strcmp(adapter,"1")) {
        const char *path = "/vendor/bin/panther_gnss";
        if (lstat(path, &st) &&
            (mount("tmpfs", "/vendor/bin", "tmpfs", MS_NOSUID|MS_NODEV, "mode=0755,size=1m") ||
             mkdir(path,0700))) return 4;
        if (lstat(path, &st) || !S_ISDIR(st.st_mode) || mount(root,path,NULL,MS_BIND,NULL)) {
            perror("private worker mount");
            return 4;
        }
    }
    execl("/bin/sh", "sh", "session-device.sh", (char *)0);
    perror("session");
    return 3;
}
