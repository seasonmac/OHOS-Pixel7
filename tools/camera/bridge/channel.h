#pragma once
#include <cerrno>
#include <cstdint>
#include "deadline.h"
#include <sys/socket.h>

namespace panther {
constexpr int socketFd = 198;
struct Packet {
    uint32_t tag, op, id, status;
};
constexpr uint32_t magic = 0x50433701;
static_assert(sizeof(Packet) == 16);
inline bool connected()
{
    int type = 0;
    socklen_t len = sizeof(type);
    sockaddr_storage address {};
    socklen_t size = sizeof(address);
    return !getsockopt(socketFd, SOL_SOCKET, SO_TYPE, &type, &len) && type == SOCK_SEQPACKET &&
           !getpeername(socketFd, reinterpret_cast<sockaddr *>(&address), &size) && address.ss_family == AF_UNIX;
}
inline bool sendPacket(const Packet &p)
{
    return send(socketFd, &p, sizeof(p), MSG_NOSIGNAL | MSG_DONTWAIT) == sizeof(p);
}
// Ready is not a camera request. A stale response, truncated packet or
// wrong peer build cannot make a new camera host publish the service.
constexpr uint32_t readyOp = 0x4b495401;
inline bool sendReady(bool factory)
{
    return sendPacket({magic, readyOp, 0, factory ? 2u : 1u});
}
inline bool waitReady(bool factory, int timeout)
{
    Packet p {};
    return connected() && Deadline(timeout).Readable(socketFd) &&
        recv(socketFd, &p, sizeof(p), MSG_TRUNC | MSG_DONTWAIT) == sizeof(p) &&
        p.tag == magic && p.op == readyOp && p.id == 0 && p.status == (factory ? 2u : 1u);
}
#if defined(HWL_KIT_CP2A) && !defined(HWL_BRIDGE)
// Stay below the system HDF synchronous transaction watchdog.
constexpr int commandWaitMs = 6500;
#else
constexpr int commandWaitMs = 22000;
#endif
inline bool receive(Packet &p)
{
    return Deadline(commandWaitMs).Readable(socketFd) &&
        recv(socketFd, &p, sizeof(p), MSG_TRUNC | MSG_DONTWAIT) == sizeof(p) &&
        p.tag == magic && p.id <= 1 && (p.op == 1 || p.op == 2 || p.op == 3 || p.op == 4);
}
// One in-flight request under the device lock. Never reuse a failed connection.
inline bool call(unsigned op, unsigned id)
{
    if (id > 1 || (op != 1 && op != 2) || !connected()) return false;
    Packet reply {};
    if (sendPacket({magic, op, id, 0}) && receive(reply) && reply.op == op &&
        reply.id == id && reply.status == 1) return true;
    shutdown(socketFd, SHUT_RDWR);
    return false;
}
// Op 3 selects the single verified CP2A YUV preview profile. A positive
// response is the HAL buffer limit, never a caller-supplied capacity.
inline bool configurePreview(unsigned id, uint32_t &maxBuffers)
{
    maxBuffers = 0;
    if (id > 1 || !connected()) return false;
    Packet reply {};
    if (sendPacket({magic, 3, id, 0}) && receive(reply) && reply.op == 3 &&
        reply.id == id && reply.status >= 1 && reply.status <= 8) {
        maxBuffers = reply.status;
        return true;
    }
    shutdown(socketFd, SHUT_RDWR);
    return false;
}
}
