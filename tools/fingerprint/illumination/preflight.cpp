// Separate read-only binary. No link to the controller or writable attributes.
#include "panel.h"
#include <cstdio>
#include <cerrno>
int main(int argc, char **)
{
    using namespace panther::spot;
    if (argc != 1) return 2;
    Panel p;
    Snapshot first{}, current{};
    if (!p.connect()) { std::perror("P10 CRTC lookup"); return 3; }
    if (!p.sample(first) || first.local != Off) {
        std::printf("crtc=%u op=%u global=%u timeout=%u mode=%u ts=%lld errno=%d\n",
            p.id, first.op, first.global, first.timeout, first.local, (long long)first.timestamp, errno);
        return 4;
    }
    for (int i = 0; i < 40; ++i) {
        usleep(2500);
        if (!p.sample(current) || current.local != Off || current.sequence < first.sequence ||
            current.timestamp < first.timestamp) return 5;
        auto frames = current.sequence - first.sequence;
        if (frames >= PeakFrames && current.timestamp > first.timestamp) {
            std::printf("crtc=%u frames=%llu interval_ns=%lld local_hbm=%u timeout_ms=%u\n", p.id,
                (unsigned long long)frames, (long long)(current.timestamp-first.timestamp),
                current.local, current.timeout);
            std::puts("FP_LHBM_PREFLIGHT_OK");
            return 0;
        }
    }
    return 6;
}
