#pragma once
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

// No writable files, JSON supplied by third parties, or device descriptors.
// One 32-bit selector from the original parent, followed by EOF.
static inline int read_one_selector(int fd, int32_t *value)
{
    unsigned char frame[sizeof(int32_t) + 1], extra;
    if (!value || recv(fd, frame, sizeof(frame), 0) != sizeof(int32_t) ||
        recv(fd, &extra, sizeof(extra), 0) != 0) return -1;
    memcpy(value, frame, sizeof(*value));
    return 0;
}

#ifdef PANTHER_UID_HOST
#include <grp.h>
#include <sys/prctl.h>
#define FP_HOST_ID 1115
static inline int accept_parent_selector(int fd, int32_t *value)
{
    struct ucred peer;
    socklen_t plen = sizeof(peer);
    int kind;
    socklen_t klen = sizeof(kind);
    if (getuid() != FP_HOST_ID || geteuid() != FP_HOST_ID ||
        getgid() != FP_HOST_ID || getegid() != FP_HOST_ID || getgroups(0, NULL) ||
        prctl(PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0) != 1 ||
        getsockopt(fd, SOL_SOCKET, SO_TYPE, &kind, &klen) || klen != sizeof(kind) ||
        kind != SOCK_SEQPACKET ||
        getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &plen) || plen != sizeof(peer) ||
        peer.uid != 0 || peer.pid <= 1 || peer.pid != getppid()) return -1;
    return read_one_selector(fd, value);
}
#endif
