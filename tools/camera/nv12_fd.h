#pragma once

#include "nv12.h"
#include <fcntl.h>
#include <linux/magic.h>
#include <sys/stat.h>
#include <sys/vfs.h>

namespace nv12 {
inline bool validTarget(int fd)
{
    struct stat st {};
    struct statfs fs {};
    constexpr int required = F_SEAL_GROW | F_SEAL_SHRINK;
    const int seals = fcntl(fd, F_GET_SEALS);
    const int flags = fcntl(fd, F_GETFL);
    return seals >= 0 && (seals & required) == required && !(seals & F_SEAL_WRITE) &&
        flags >= 0 && (flags & O_ACCMODE) == O_RDWR &&
        fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && !st.st_nlink &&
        st.st_size == static_cast<off_t>(size) && fstatfs(fd, &fs) == 0 && fs.f_type == TMPFS_MAGIC;
}
} // namespace nv12
