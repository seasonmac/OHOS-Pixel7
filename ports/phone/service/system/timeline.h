#pragma once
#include <atomic>
#include <cstdint>
#include <algorithm>
namespace sa30 {
struct Timeline {
    uint64_t epoch=1;
    int64_t anchor=0, pts=0, freeze=0;
    bool running=false, paused=false, completed=false, inputEnd=false, bound=false;
    // Automatic B only. Observe the first processed PCM block on the
    // serialized video path, without touching the shared Pipe ABI.
    int64_t pcmOffset=-1;
    int64_t automaticDue(int64_t elapsed, bool pcmReady) {
        if (running && pcmOffset<0 && (pcmReady || elapsed>100000))
            pcmOffset=elapsed<=100000 ? elapsed : 0;
        return elapsed-3000000-std::max<int64_t>(0,pcmOffset);
    }
    bool bind(int pid, uint64_t surface, int codec, unsigned track, unsigned candidates) {
        bound=pid>0 && surface && codec>=0 && track && candidates==1;
        return bound;
    }
    bool start(int64_t now, int64_t p) {
        if (!bound || running || completed) return false;
        // A pause can precede the first PTS, including after a paused seek.
        // Only time after this generation starts belongs to its pause interval.
        if (paused) freeze=now;
        anchor=now; pts=p; running=true;
        return true;
    }
    void pause(int64_t now) {
        if (!paused) {freeze=now; paused=true;}
    }
    void play(int64_t now) {
        if (paused && running) anchor+=now-freeze;
        paused=false;
    }
    int64_t capture(int64_t now) const {
        return running ? (paused ? freeze : now)-anchor : 0;
    }
    int64_t due(int64_t now) const {
        int64_t elapsed=capture(now);
        if (!bound || !running || elapsed<3000000 || completed) return INT64_MIN;
        return pts+elapsed-3000000;
    }
    void flush() {
        ++epoch; pcmOffset=-1; running=false; completed=false; inputEnd=false;
    }
    bool end(uint64_t generation, bool videoDone, bool audioDone) {
        if (generation!=epoch || !inputEnd || paused || completed || !videoDone || !audioDone) return false;
        completed=true; return true;
    }
};
// One writer, one reader. Cursors are monotone sample numbers, not bytes.
template <uint64_t N> struct Ring {
    static_assert(std::atomic<uint64_t>::is_always_lock_free);
    std::atomic<uint64_t> read{0},write{0};
    int16_t samples[N]{};
    bool send(const int16_t* src, uint64_t n) {
        auto w=write.load(std::memory_order_relaxed), r=read.load(std::memory_order_acquire);
        if (n>N || w<r || w-r>N-n || w>UINT64_MAX-n) return false;
        for (uint64_t i=0;i<n;++i) samples[(w+i)%N]=src[i];
        write.store(w+n,std::memory_order_release);
        return true;
    }
    uint64_t take(int16_t* dst, uint64_t n) {
        auto r=read.load(std::memory_order_relaxed), w=write.load(std::memory_order_acquire);
        if (w<r || w-r>N) return 0;
        n=std::min(n,w-r);
        for (uint64_t i=0;i<n;++i) dst[i]=samples[(r+i)%N];
        read.store(r+n,std::memory_order_release);
        return n;
    }
};
struct Pipe {
    std::atomic<uint32_t> live{0}, rate{0}, state{0}, overflow{0};
    std::atomic<bool> drainRequested{false};
    std::atomic<uint64_t> tailStart{0};
    std::atomic<uint64_t> frames{0}, consumed{0}, head{0}, stamp{0}, pulse{0};
    Ring<32000> input;
    Ring<240000> output;
};
}
