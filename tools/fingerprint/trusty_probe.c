// Pixel 7 Trusty transport check. No SEND_MSG, device writes or storage sessions.
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

#define TIPC_IOC_CONNECT _IOW('r', 0x80, char *)
_Static_assert(sizeof(char *) == 8, "requires arm64");

static void metadata(const char *path)
{
    struct stat st;
    if (lstat(path, &st) != 0) {
        printf("unseen %s errno=%d\n", path, errno);
        return;
    }
    printf("present %s mode=%o uid=%u gid=%u\n", path, (unsigned)st.st_mode,
           (unsigned)st.st_uid, (unsigned)st.st_gid);
}

static int state(int fd, int connected)
{
    struct pollfd p = {.fd = fd, .events = POLLOUT};
    int n = poll(&p, 1, 0);
    printf("poll connected=%d n=%d mask=0x%x\n", connected, n, (unsigned)p.revents);
    return n == 1 && (p.revents & (POLLOUT | POLLERR | POLLNVAL | POLLHUP)) ==
        (connected ? POLLOUT : POLLOUT | POLLERR);
}

int main(void)
{
    const char *ipc = "/dev/trusty-ipc-dev0";
    metadata(ipc);
    metadata("/dev/sg1");
    metadata("/dev/dma_heap/system");
    metadata("/data/vendor/ss");
    metadata("/data/vendor/ss/persist");
    metadata("/mnt/vendor/persist");
    metadata("/mnt/vendor/persist/ss");
    metadata("/vendor/bin/storageproxyd");
    metadata("/vendor/bin/trusty_apploader");
    metadata("/vendor/firmware/g7.app");
    fflush(stdout);
    int fd = open(ipc, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        printf("open errno=%d\n", errno);
        return 2;
    }
    struct stat st;
    int ok = fstat(fd, &st) == 0 && S_ISCHR(st.st_mode) && state(fd, 0);
    if (ok) {
        if (ioctl(fd, TIPC_IOC_CONNECT, "com.android.trusty.apploader") != 0) {
            printf("connect errno=%d\n", errno);
            ok = 0;
        } else {
            ok = state(fd, 1);
        }
    }
    if (close(fd) || !ok)
        return 3;
    puts("APPLOADER_CONNECTED_CLOSED");
    return 0;
}
