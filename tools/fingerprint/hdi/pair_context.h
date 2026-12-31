#pragma once
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

// Never let this test use the default Binder context. The parent creates
// this node after unshare, before starting either side of the transaction.
static inline int private_binder(void)
{
    struct stat node, binder;
    struct ucred peer;
    socklen_t len = sizeof(peer);
    return !getsockopt(0, SOL_SOCKET, SO_PEERCRED, &peer, &len) &&
        len == sizeof(peer) && peer.uid == 0 && peer.pid > 1 &&
        !stat("/mnt/panther-fp", &node) && S_ISCHR(node.st_mode) &&
        !stat("/dev/binder", &binder) && binder.st_rdev == node.st_rdev &&
        node.st_dev == binder.st_dev && node.st_ino == binder.st_ino;
}
