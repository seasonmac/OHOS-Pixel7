#pragma once
#include <sys/stat.h>
#include <cstdlib>
namespace sa30 {
inline bool sameTicket(const char *path, const struct stat& old) {
    struct stat s{};
    if(lstat(path,&s) || !S_ISREG(s.st_mode) || (s.st_mode & 077) ||
        s.st_uid!=old.st_uid || s.st_ino!=old.st_ino || s.st_dev!=old.st_dev ||
        s.st_size!=old.st_size) return false;
#ifdef __APPLE__
    return s.st_ctimespec.tv_sec==old.st_ctimespec.tv_sec && s.st_ctimespec.tv_nsec==old.st_ctimespec.tv_nsec;
#else
    return s.st_ctim.tv_sec==old.st_ctim.tv_sec && s.st_ctim.tv_nsec==old.st_ctim.tv_nsec;
#endif
}
}
