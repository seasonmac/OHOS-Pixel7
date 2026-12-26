#pragma once
#include "../bridge/preview.h"
#ifdef HWL_KIT_DISPLAY
#if !defined(HWL_KIT_SYNTH) || defined(HWL_KIT_CP2A)
#error "Display markers require the synthetic CameraKit worker"
#endif
#include "display_marker.h"
#endif

// Probe-only peer. Never opens a camera or emits HWL evidence.
static int syntheticWorker(unsigned frames)
{
    if (setgroups(0, nullptr) || setgid(3028) || setuid(3028)) return 91;
#ifdef HWL_KIT_SYNTH
    if (!panther::sendReady(false)) return 95;
#endif
    for (unsigned id : {0u, 1u}) {
        for (unsigned step = 0; step < frames + 3; ++step) {
            unsigned op = step == 0 ? 1 : step == 1 ? 3 : step == frames + 2 ? 2 : 4;
            panther::Packet p {};
            if (!panther::receive(p)) return 92;
#ifdef HWL_KIT_SYNTH
            printf("synthetic_command=%u camera=%u step=%u\n", p.op, p.id, step);
#endif
#ifdef HWL_KIT_STREAM
            if (step >= 3 && p.op == 2) op = 2;
            if (op == 4) usleep(33000);
#endif
            if (p.op != op || p.id != id || p.status) return 92;
            if (op == 4) {
#ifdef HWL_KIT_DISPLAY
                // Let the composition test sample the first marker before
                // the remaining burst. Never pace the hardware worker here.
                if (step > 2) usleep(step == 3 ? 800000 : 33000);
#endif
                if (!panther::producePreview(id, [&](int fd, uint64_t *stamp) {
                    static uint8_t data[panther::previewBytes];
#ifdef HWL_KIT_DISPLAY
                    if (!panther::displayMarker(data, id, step - 2)) return false;
#else
                    memset(data, 90 + id + step - 2, sizeof(data));
                    for (size_t j = 640 * 480; j < sizeof(data); j += 2) {
                        data[j] = 39 + step;
                        data[j + 1] = 189 - step;
                    }
#endif
                    *stamp = 1000000000ULL + id * frames + step - 2;
                    return pwrite(fd, data, sizeof(data), 0) == sizeof(data);
                })) return 93;
#ifdef HWL_KIT_DISPLAY
                printf("synthetic_display camera=%u frame=%u pattern=gray4\n", id, step - 1);
#endif
            } else if (!panther::sendPacket({panther::magic, op, id, op == 3 ? 4u : 1u})) return 94;
            if (op == 2) break;
        }
    }
    return 0;
}
