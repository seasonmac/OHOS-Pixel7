#pragma once
#include "gnss_ipc.h"
#include <errno.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

// The listening socket exists in the original network namespace. Once
// authenticated, the accepted endpoint stays connected across unshare().
enum { BROKER_START = 0x50474e31u, LOCATION_UID = 1022, BROKER_FD = 9 };
static inline socklen_t brokerAddress(struct sockaddr_un *address)
{
    static const char name[] = "\0panther.gnss.receiver.v1";
    address->sun_family = AF_UNIX;
    __builtin_memcpy(address->sun_path, name, sizeof(name)-1);
    return offsetof(struct sockaddr_un, sun_path) + sizeof(name)-1;
}
static inline int brokerPeer(int fd, uid_t uid)
{
#ifdef __linux__
    struct ucred peer;
    socklen_t len = sizeof(peer);
    return getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &len) == 0 &&
        len == sizeof(peer) && peer.pid > 0 && peer.uid == uid;
#else
    // Host tests supply an already connected socket pair.
    (void)fd;
    (void)uid;
    return 0;
#endif
}

static inline int sendStart(int fd, uint32_t rate)
{
    if (!rate || rate > 60000) return -1;
    Header start = {BROKER_START, rate};
    return send(fd, &start, sizeof(start), MSG_NOSIGNAL | MSG_DONTWAIT) == sizeof(start) ? 0 : -1;
}

static inline int readStart(int fd)
{
    struct pollfd event = {fd, POLLIN, 0};
    Header h;
    if (poll(&event, 1, 1000) != 1 || event.revents != POLLIN ||
        recv(fd, &h, sizeof(h), MSG_TRUNC | MSG_DONTWAIT) != sizeof(h) ||
        h.kind != BROKER_START || !h.value || h.value > 60000) return -1;
    return (int)h.value;
}
