#pragma once
#include "timeline.h"

namespace sa30 {
// One per bound generation. Only the Qwen reader also reads inputEnd.
struct EndOfStream {
    std::atomic<uint64_t> inputEnd{UINT64_MAX};
    uint64_t pcmEnd=0, guardEnd=0;

    void reset() {
        inputEnd=UINT64_MAX;
        pcmEnd=guardEnd=0;
    }
    void seal(Pipe& p) {
        p.drainRequested=true;
        const unsigned rate=p.rate.load();
        const uint64_t start=p.tailStart.load();
        if(inputEnd!=UINT64_MAX || !rate || !start) return;
        // First empty renderer pull after the last video decision. The
        // original PCM ring contains exactly three seconds at this point.
        pcmEnd=start+3ULL*rate;
        inputEnd=p.input.write.load();
    }
    uint64_t remaining(uint64_t read) const {
        const auto end=inputEnd.load();
        return end>read ? end-read : 0;
    }
    bool ready(const Pipe& p, bool video, bool finished) {
        if(!pcmEnd || !video || !finished || p.frames<pcmEnd ||
           p.output.read.load()!=p.output.write.load()) {
            guardEnd=0;
            return false;
        }
        // Allow queued renderer blocks to reach the sink. Count actual PCM
        // progress, so a paused or stalled renderer cannot satisfy this guard.
        if(!guardEnd) guardEnd=p.frames.load()+p.rate.load()/5;
        return p.frames>=guardEnd;
    }
};
}
