#pragma once
#include "../bridge/preview.h"

// Probe-only peer. Never opens a camera or emits HWL evidence.
static int syntheticWorker()
{
    if (setgroups(0, nullptr) || setgid(3028) || setuid(3028)) return 91;
    for (unsigned id : {0u, 1u}) {
        for (unsigned op : {1u, 3u, 4u, 2u}) {
            panther::Packet p {};
            if (!panther::receive(p) || p.op != op || p.id != id || p.status) return 92;
            if (op == 4) {
                if (!panther::producePreview(id, [&](int fd, uint64_t *stamp) {
                    static uint8_t data[panther::previewBytes];
                    memset(data, 90 + id, sizeof(data));
                    *stamp = 1000000000ULL + id;
                    return pwrite(fd, data, sizeof(data), 0) == sizeof(data);
                })) return 93;
            } else if (!panther::sendPacket({panther::magic, op, id, op == 3 ? 4u : 1u})) return 94;
        }
    }
    return 0;
}
