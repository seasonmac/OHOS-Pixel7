#pragma once
#include "channel.h"
#include <cstring>
#include <fcntl.h>
#include <sys/mman.h>
#include <linux/memfd.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace panther {
#ifdef HWL_KIT_STREAM
constexpr unsigned previewLimit = 120;
#else
constexpr unsigned previewLimit = 8;
#endif
constexpr size_t previewBytes = 640u * 480u * 3u / 2u;
constexpr int previewSeals = F_SEAL_GROW | F_SEAL_SHRINK | F_SEAL_WRITE | F_SEAL_SEAL;
struct ImagePacket {
    Packet header;
    uint64_t timestamp;
};
static_assert(sizeof(ImagePacket) == 24);

struct ScopedFd {
    int fd = -1;
    ScopedFd() = default;
    ScopedFd(const ScopedFd &) = delete;
    ScopedFd &operator=(const ScopedFd &) = delete;
    ~ScopedFd() { if (fd >= 0) close(fd); }
};

inline bool sendPreview(unsigned id, uint64_t timestamp, int fd)
{
    if (!timestamp || id > 1 || fcntl(fd, F_ADD_SEALS, previewSeals) < 0) return false;
    ImagePacket packet {{magic, 4, id, previewBytes}, timestamp};
    alignas(cmsghdr) unsigned char control[CMSG_SPACE(sizeof(int))] {};
    iovec vec {&packet, sizeof(packet)};
    msghdr msg {};
    msg.msg_iov = &vec;
    msg.msg_iovlen = 1;
    msg.msg_control = control;
    msg.msg_controllen = sizeof(control);
    auto *c = CMSG_FIRSTHDR(&msg);
    c->cmsg_level = SOL_SOCKET;
    c->cmsg_type = SCM_RIGHTS;
    c->cmsg_len = CMSG_LEN(sizeof(int));
    std::memcpy(CMSG_DATA(c), &fd, sizeof(fd));
    return sendmsg(socketFd, &msg, MSG_DONTWAIT | MSG_NOSIGNAL) == sizeof(packet);
}

// Only anonymous buffers created here can be passed to the camera plug-in.
template<class Fill> bool producePreview(unsigned id, Fill fill)
{
    ScopedFd frame;
    frame.fd = syscall(SYS_memfd_create, "panther-preview", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (frame.fd < 0 || ftruncate(frame.fd, previewBytes) ||
        fcntl(frame.fd, F_ADD_SEALS, F_SEAL_GROW | F_SEAL_SHRINK) < 0) return false;
    uint64_t timestamp = 0;
    return fill(frame.fd, &timestamp) && sendPreview(id, timestamp, frame.fd);
}

inline bool receivePreview(unsigned id, ScopedFd &frame, uint64_t &timestamp)
{
    if (frame.fd >= 0 || !Deadline(10000).Readable(socketFd)) return false;
    ImagePacket packet {};
    iovec vec {&packet, sizeof(packet)};
    alignas(cmsghdr) unsigned char control[CMSG_SPACE(sizeof(int))] {};
    msghdr msg {};
    msg.msg_iov = &vec;
    msg.msg_iovlen = 1;
    msg.msg_control = control;
    msg.msg_controllen = sizeof(control);
    ssize_t n = recvmsg(socketFd, &msg, MSG_CMSG_CLOEXEC | MSG_DONTWAIT);
    if (n < 0) return false;
    // Alignment may admit two descriptors. Close all extras even on malformed replies.
    unsigned count = 0;
    static_assert(sizeof(control) < 2 * sizeof(cmsghdr), "at most one control header");
    auto *c = CMSG_FIRSTHDR(&msg);
    if (c && c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_RIGHTS) {
        for (size_t i = 0; CMSG_LEN((i + 1) * sizeof(int)) <= c->cmsg_len; ++i) {
            int fd;
            std::memcpy(&fd, CMSG_DATA(c) + i * sizeof(int), sizeof(fd));
            if (++count == 1) frame.fd = fd;
            else close(fd);
        }
    }
    struct stat st {};
    auto &h = packet.header;
    if (count != 1 || n != sizeof(packet) || (msg.msg_flags & (MSG_CTRUNC | MSG_TRUNC)) ||
        h.tag != magic || h.op != 4 || h.id != id || h.status != previewBytes ||
        !packet.timestamp || packet.timestamp > INT64_MAX || fstat(frame.fd, &st) ||
        !S_ISREG(st.st_mode) || st.st_size != previewBytes ||
        fcntl(frame.fd, F_GET_SEALS) != previewSeals) return false;
    timestamp = packet.timestamp;
    return true;
}

// Data lifetime ends when the synchronous consumer returns.
template<class Sink> bool requestPreview(unsigned id, Sink sink)
{
    if (id > 1 || !connected()) return false;
    ScopedFd frame;
    uint64_t timestamp = 0;
    if (!sendPacket({magic, 4, id, 0}) || !receivePreview(id, frame, timestamp)) {
        shutdown(socketFd, SHUT_RDWR);
        return false;
    }
    void *data = mmap(nullptr, previewBytes, PROT_READ, MAP_SHARED, frame.fd, 0);
    if (data == MAP_FAILED) return false;
    bool ok = sink(static_cast<const uint8_t *>(data), previewBytes, timestamp);
    return munmap(data, previewBytes) == 0 && ok;
}
}
