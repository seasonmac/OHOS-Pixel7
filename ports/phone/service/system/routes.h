#pragma once
#include <cstdint>
#include <set>

namespace sa30 {
inline uint64_t routeKey(int pid, unsigned track) {
    return (uint64_t(pid)<<32)|track;
}

// Called on renderer control events only. Preserve a single paused session,
// but never let a background player veto the only running track.
struct Routes {
    std::set<uint64_t> running;
    uint64_t selected=0;
    bool paused=false;
    // True invalidates the shared pipe, including PCM queued before a seek.
    bool update(uint64_t key, int what) {
        // Flush is a discontinuity, not a change to playback state. IJK can
        // flush a running track after Start without ever issuing another Start.
        if (what == 3) return selected != 0 && selected == key;
        const auto previous = selected;
        if (what==1) running.insert(key);
        else running.erase(key);
        if (!running.empty()) {
            selected=running.size()==1 ? *running.begin() : 0;
            paused=false;
        } else if (key==selected) {
            paused=what==2;
            if (!paused) selected=0;
        }
        return previous != selected;
    }
};
}
