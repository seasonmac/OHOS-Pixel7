#pragma once

#include <cstdint>

namespace nv12 {
// Accessed by the serialized capture path. A failed submit, fence wait,
// conversion or unlock leaves the sequence terminal until session teardown.
class Sequence {
public:
    // A sequence reuses the same HAL buffers. Its request count must not
    // change the size of the pool, return mask, or the one-shot path.
    static constexpr unsigned bufferLimit = 8;
#ifdef HWL_KIT_STREAM
    static constexpr unsigned frameLimit = 120;
#else
    static constexpr unsigned frameLimit = 8;
#endif
    uint32_t begin(unsigned camera, uint64_t usage, bool managed, unsigned maximum, bool preview)
    {
        if (pending_ || number_ >= frameLimit || camera > 1 || !maximum || maximum > bufferLimit) return 0;
        if (number_ && (!preview || !preview_ || !last_ || camera != camera_ || usage != usage_ ||
            managed != managed_ || maximum != maximum_)) return 0;
        camera_ = camera;
        usage_ = usage;
        managed_ = managed;
        maximum_ = maximum;
        preview_ = preview;
        pending_ = true;
        return ++number_;
    }

    bool complete(uint64_t shutter)
    {
        if (!pending_ || shutter <= last_ || shutter > INT64_MAX) return false;
        last_ = shutter;
        pending_ = false;
        return true;
    }

    bool idle() const { return !pending_; }

private:
    uint64_t last_ = 0, usage_ = 0;
    uint32_t number_ = 0;
    unsigned maximum_ = 0, camera_ = 0;
    bool pending_ = false, managed_ = false, preview_ = false;
};
} // namespace nv12
