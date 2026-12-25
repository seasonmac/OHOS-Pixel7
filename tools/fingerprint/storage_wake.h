#pragma once
static int kernel_wake(int acquire)
{
    char buf[80];
    // Linux takes nanoseconds. Bound stale locks even on abrupt process death.
    int len = snprintf(buf, sizeof(buf), "panther_ufs_seq_%ld%s", (long)getpid(),
                       acquire ? " 60000000000" : "");
    if (len <= 0 || (size_t)len >= sizeof(buf))
        return -1;
    const char *path = acquire ? "/sys/power/wake_lock" : "/sys/power/wake_unlock";
    int fd;
    do {
        fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    } while (fd < 0 && errno == EINTR);
    if (fd < 0)
        return -1;
    ssize_t n;
    do {
        n = write(fd, buf, (size_t)len);
    } while (n < 0 && errno == EINTR);
    int err = n < 0 ? errno : n != len ? EIO : 0;
    if (close(fd) && !err)
        err = errno;
    return err ? -1 : 0;
}
