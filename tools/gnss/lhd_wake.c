// For a single, isolated CP2A lhd test lasting less than 20 seconds.
// Do not install globally. Timed Linux wakeup sources survive SIGKILL
// only until the requested deadline. The kernel expects nanoseconds.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int wake(int acquire, const char *id)
{
    char buf[112];
    const char *path = acquire ? "/sys/power/wake_lock" : "/sys/power/wake_unlock";
    if (!id || !*id || strnlen(id, 65) > 64 ||
        strspn(id, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-.:") != strlen(id)) {
        fprintf(stderr, "lhd_wake invalid id\n");
        errno = EINVAL;
        return -1;
    }
    int len = snprintf(buf, sizeof(buf), "panther_gnss_%s%s", id, acquire ? " 20000000000" : "");
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    int err = fd < 0 ? errno : 0;
    if (!err) {
        ssize_t n;
        do {
            n = write(fd, buf, (size_t)len);
        } while (n < 0 && errno == EINTR);
        if (n != len) err = n < 0 ? errno : EIO;
        close(fd);
    }
    fprintf(stderr, "lhd_wake %s %s errno=%d\n", acquire ? "acquire" : "release", id, err);
    if (!err) return 0;
    errno = err;
    return -1;
}

int acquire_wake_lock(int lock, const char *id)
{
    if (lock != 1) {
        errno = EINVAL;
        return -1;
    }
    return wake(1, id);
}

int release_wake_lock(const char *id)
{
    return wake(0, id);
}
