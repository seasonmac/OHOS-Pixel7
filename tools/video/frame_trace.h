#pragma once
#include <cstdio>
#include <ctime>
#include <hilog/log.h>

// One instance per producer or consumer, touched only on its owning thread.
// Report batches to keep HiLog traffic off most frame submissions.
struct PantherFrameTrace {
    static long long now() {
        timespec t{};
        clock_gettime(CLOCK_MONOTONIC, &t);
        return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
    }
    char batch[700]{};
    unsigned count = 0, used = 0;
    void record(const char *stage, long long pts, long long ready, long long begin) {
        const auto end = now();
        const int size = std::snprintf(batch + used, sizeof(batch) - used, " %u,%lld,%lld,%lld,%lld",
                                       ++count, pts, ready, begin, end);
        if (size < 0 || static_cast<unsigned>(size) >= sizeof(batch) - used) {
            OH_LOG_Print(LOG_APP, LOG_ERROR, 0x1200, "FramePath", "overflow");
            used = 0;
            return;
        }
        used += size;
        if (count % 10 == 0) {
            OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "FramePath", "%{public}s%{public}s", stage, batch);
            used = 0;
        }
    }
};
