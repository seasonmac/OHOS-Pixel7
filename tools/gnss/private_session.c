// Only run the bounded test in new mount and network namespaces.
#define _GNU_SOURCE
#include <sched.h>
#include <stdio.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

int main(void)
{
    if (unshare(CLONE_NEWNS | CLONE_NEWNET) ||
        mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        mount("tmpfs", "/data/vendor", "tmpfs", MS_NOSUID|MS_NODEV|MS_NOEXEC, "mode=0700,size=16m") ||
        mkdir("/data/vendor/gps", 0700) ||
        mount("tmpfs", "/vendor/etc", "tmpfs", MS_NOSUID|MS_NODEV|MS_NOEXEC, "mode=0755,size=2m") ||
        mkdir("/vendor/etc/gnss", 0755)) {
        perror("isolation");
        return 2;
    }
    execl("/bin/sh", "sh", "session-device.sh", (char *)0);
    perror("session");
    return 3;
}
