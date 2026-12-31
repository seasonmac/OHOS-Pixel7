#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>

namespace VideoPool {
struct Au {
    uint64_t seq;
    uint64_t epoch;
    uint64_t end;
    int64_t pts;
    int64_t capturedUs;
    uint32_t offset;
    uint32_t size;
    uint32_t flags;
    bool eos;
};

inline int64_t MonoUs()
{
    return std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}

// One producer, one consumer. The SA allocates the mapping and controls release time.
// Wrap pads to the next region so a V4L2 send always sees a single contiguous AU.
struct AuRing {
    static constexpr uint32_t Capacity = 32U << 20;
    static constexpr uint32_t MaxAu = 4U << 20;
    static constexpr uint32_t Count = 192;
    static_assert(std::atomic<uint64_t>::is_always_lock_free);
    uint64_t epoch = 0;
    std::atomic<int64_t> first{INT64_MIN};
    std::atomic<int64_t> due{INT64_MIN};
    std::atomic<uint64_t> read{0}, written{0}, released{0};
    std::atomic<bool> cancelled{false};
    uint64_t allocated = 0;
    bool sealed = false;
    Au slots[Count];
    uint8_t bytes[Capacity];

    bool push(uint64_t generation, const uint8_t *data, uint32_t size, int64_t pts, uint32_t flags, bool eos,
              bool publishInputTime = true)
    {
        uint64_t w = written.load(std::memory_order_relaxed);
        uint64_t r = read.load(std::memory_order_acquire);
        uint64_t freed = released.load(std::memory_order_acquire);
        if (cancelled || generation != epoch || sealed || w < r || w - r >= Count || w == UINT64_MAX ||
            (eos ? size != 0 : (!data || !size || size > MaxAu || pts == INT64_MIN)) ||
            allocated < freed || allocated > UINT64_MAX - Capacity) return false;
        uint32_t offset = allocated % Capacity;
        uint32_t pad = offset + size > Capacity ? Capacity - offset : 0;
        if (allocated - freed > Capacity - pad - size) return false;
        if (pad) offset = 0;
        if (size) std::memcpy(bytes + offset, data, size);
        allocated += pad + size;
        slots[w % Count] = {w + 1, epoch, allocated, pts, MonoUs(), offset, size, flags, eos};
        if (publishInputTime && !w && !eos) first.store(pts, std::memory_order_release);
        sealed = eos;
        written.store(w + 1, std::memory_order_release);
        return true;
    }

    // C has a primary decoder. Anchor on its first accepted Render, not on compressed input.
    bool startReplay(uint64_t generation, int64_t pts)
    {
        if (cancelled || generation != epoch || pts == INT64_MIN || !written.load(std::memory_order_acquire)) {
            return false;
        }
        int64_t empty = INT64_MIN;
        return first.compare_exchange_strong(empty, pts);
    }

    bool peek(uint64_t generation, int64_t limit, Au &a) const
    {
        uint64_t r = read.load(std::memory_order_relaxed);
        uint64_t w = written.load(std::memory_order_acquire);
        if (cancelled || epoch != generation || r >= w || w - r > Count || limit == INT64_MIN) return false;
        a = slots[r % Count];
        return a.seq == r + 1 && a.epoch == generation && (a.eos || a.pts <= limit) &&
            a.size <= MaxAu && a.offset < Capacity && a.size <= Capacity - a.offset &&
            (a.eos ? !a.size : a.size > 0) && a.end >= released.load() &&
            a.end - released.load() <= Capacity && a.end >= a.size && (a.end - a.size) % Capacity == a.offset;
    }

    bool pop(uint64_t generation, const Au &a)
    {
        if (cancelled || generation != epoch || a.epoch != epoch || !a.seq || a.seq - 1 != read.load()) return false;
        released.store(a.end, std::memory_order_release);
        read.store(a.seq, std::memory_order_release);
        return true;
    }
};
}
