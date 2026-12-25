// Private libandroid.so subset for DarwiNN's TFLite model transport.
// There is no Binder or ashmem device dependency. No buffer mapping here.
#define _GNU_SOURCE
#include <android/sharedmem.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/memfd.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

int ASharedMemory_create(const char *name, size_t size)
{
    if (!size || size > INT64_MAX) {
        errno = EINVAL;
        return -1;
    }
    int fd = memfd_create(name ? name : "camera-model", MFD_ALLOW_SEALING | MFD_CLOEXEC);
    if (fd >= 0 && !ftruncate(fd, (off_t)size) &&
        !fcntl(fd, F_ADD_SEALS, F_SEAL_GROW | F_SEAL_SHRINK)) {
        fprintf(stderr, "hwl sharedmem memfd=1\n");
        return fd;
    }
    int saved = errno;
    if (fd >= 0) close(fd);
    fprintf(stderr, "hwl sharedmem create errno=%d\n", saved);
    errno = saved;
    return -1;
}

size_t ASharedMemory_getSize(int fd)
{
    struct stat st;
    if (fcntl(fd, F_GET_SEALS) < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0) return 0;
    return (size_t)st.st_size;
}

int ASharedMemory_setProt(int fd, int prot)
{
    // Match Android's memfd write restriction. Existing mappings remain
    // valid. Linux seals do not implement a denial of subsequent reads.
    if (prot & ~(PROT_READ | PROT_WRITE | PROT_EXEC)) {
        errno = EINVAL;
        return -1;
    }
    if (!(prot & PROT_READ)) {
        errno = ENOTSUP;
        return -1;
    }
    int seals = fcntl(fd, F_GET_SEALS);
    if (seals < 0) return -1;
    if (seals & (F_SEAL_WRITE | F_SEAL_FUTURE_WRITE)) {
        if (!(prot & PROT_WRITE)) return 0;
        errno = EPERM;
        return -1;
    }
    return (prot & PROT_WRITE) ? 0 : fcntl(fd, F_ADD_SEALS, F_SEAL_FUTURE_WRITE);
}
