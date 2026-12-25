// Host-only syscall capture, never accesses sysfs.
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int fail;
static const char *path;
static char value[112];

static int capture_open(const char *p, int flags)
{
    assert(flags == (O_WRONLY | O_CLOEXEC));
    path = p;
    if (fail == 1) {
        errno = EACCES;
        return -1;
    }
    return 41;
}

static ssize_t capture_write(int fd, const void *buf, size_t len)
{
    assert(fd == 41 && len < sizeof(value));
    memcpy(value, buf, len);
    value[len] = 0;
    return (ssize_t)len - (fail == 2);
}

static int capture_close(int fd)
{
    assert(fd == 41);
    return 0;
}

#define open capture_open
#define write capture_write
#define close capture_close
#include "lhd_wake.c"

int main(void)
{
    assert(acquire_wake_lock(0, "LHD") == -1 && errno == EINVAL);
    assert(acquire_wake_lock(1, "LHD 60000") == -1 && errno == EINVAL);
    assert(release_wake_lock(NULL) == -1 && errno == EINVAL);
    assert(!path);
    assert(acquire_wake_lock(1, "LHD") == 0);
    assert(!strcmp(path, "/sys/power/wake_lock"));
    assert(!strcmp(value, "panther_gnss_LHD 20000000000"));
    assert(release_wake_lock("LHD") == 0);
    assert(!strcmp(path, "/sys/power/wake_unlock"));
    assert(!strcmp(value, "panther_gnss_LHD"));
    fail = 1;
    assert(acquire_wake_lock(1, "LHD") == -1 && errno == EACCES);
    fail = 2;
    assert(release_wake_lock("LHD") == -1 && errno == EIO);
}
