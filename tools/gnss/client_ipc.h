#pragma once
#include "gnss_ipc.h"
#include <errno.h>
#include <poll.h>
#include <stdatomic.h>
#include <sys/socket.h>

static bool ipc, broker;
static atomic_bool channelFailed;
static uint32_t intervalMs = 1000;

static void transmit(const void *data, size_t size)
{
    if (!ipc || channelFailed) return;
    ssize_t n;
    do {
        n = send(WORKER_FD, data, size, MSG_NOSIGNAL | MSG_DONTWAIT);
    } while (n < 0 && errno == EINTR);
    if (n != (ssize_t)size) {
        channelFailed = true;
        shutdown(WORKER_FD, SHUT_RDWR);
    }
}
static void control(uint32_t type, uint32_t value)
{
    Header h = {type, value};
    transmit(&h, sizeof(h));
}

// CP2A convert_location copies these exact fields from its 112-byte ABI.
static void publishFix(const void *p, uint16_t flags)
{
    Fix fix = {.h = {FIX, flags & 17u}};
    const char *data = p;
    memcpy(&fix.latitude, data + 16, 8);
    memcpy(&fix.longitude, data + 24, 8);
    if (flags & 16) memcpy(&fix.accuracy, data + 48, 4);
    memcpy(&fix.timeMs, data + 56, 8);
    transmit(&fix, sizeof(fix));
}

static bool publishSatellites(const void *p, unsigned count, bool legacy)
{
    if (!p || count > (legacy ? 32u : 64u)) return false;
    Satellites sats = {.h = {SATELLITES, count}};
    size_t stride = legacy ? 24 : 40;
    for (unsigned i = 0; i < count; ++i) {
        const char *entry = (const char *)p + 16 + stride * i;
        size_t size;
        memcpy(&size, entry, 8);
        if (size != stride) return false;
        Sv *sv = &sats.list[i];
        if (legacy) {
            int prn;
            memcpy(&prn, entry + 8, 4);
            if (prn < 1 || prn > INT16_MAX) return false;
            sv->id = (int16_t)prn;
        } else {
            memcpy(&sv->id, entry + 8, 2);
            memcpy(&sv->constellation, entry + 10, 1);
            sv->flags = entry[28] & 15;
            if (sv->flags & 8) memcpy(&sv->carrier, entry + 24, 4);
        }
        memcpy(&sv->cn0, entry + 12, 4);
        memcpy(&sv->elevation, entry + 16, 4);
        memcpy(&sv->azimuth, entry + 20, 4);
    }
    transmit(&sats, sizeof(Header) + count * sizeof(Sv));
    return true;
}

// Only the broker owns the recovery acknowledgement. A clean deadline
// is distinct from transport loss, cancellation or a failed HAL stop.
enum StopReason { TRANSPORT_FAILED, REQUESTED_STOP, BROKER_LIMIT };
#ifdef GNSS_TEST_LIMIT_8S
enum { BROKER_LIMIT_MS = 8000 };
#else
enum { BROKER_LIMIT_MS = 60000 };
#endif
static int64_t ms(void);
static enum StopReason awaitStop(int64_t started)
{
    Header h;
    struct pollfd fd = {WORKER_FD, POLLIN, 0};
    const int64_t deadline = broker ? started + BROKER_LIMIT_MS : ms() + 65000;
    for (;;) {
        // An interrupted poll must not restart the authorization window.
        int64_t remaining = deadline - ms();
        int rc = poll(&fd, 1, remaining > 0 ? (int)remaining : 0);
        if (!rc) return broker ? BROKER_LIMIT : TRANSPORT_FAILED;
        if (rc < 0 && errno == EINTR && remaining > 0) continue;
        if (rc < 0 || fd.revents != POLLIN) return TRANSPORT_FAILED;
        break;
    }
    ssize_t n;
    do {
        n = recv(WORKER_FD, &h, sizeof(h), MSG_TRUNC | MSG_DONTWAIT);
    } while (n < 0 && errno == EINTR);
    return n == sizeof(h) && h.kind == STOP && h.value == 0 ? REQUESTED_STOP : TRANSPORT_FAILED;
}
