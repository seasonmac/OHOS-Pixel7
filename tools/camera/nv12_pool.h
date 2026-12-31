#pragma once

#include "bridge/deadline.h"
#include <fcntl.h>
#include <unistd.h>

namespace nv12 {
// Record HAL returns under callbackMutex. Do not block a HAL callback on a
// fence that may depend on that callback or on another buffer's return.
class Returns {
public:
    static constexpr unsigned limit = 8;
    Returns() = default;
    Returns(const Returns &) = delete;
    Returns &operator=(const Returns &) = delete;
    ~Returns() { Clear(); }

    bool Add(uint64_t id, unsigned issued, int fence = -1)
    {
        if (!id || id > issued || issued > limit || fence < -1) return false;
        const unsigned bit = 1u << (id - 1);
        if (mask_ & bit) return false;
        if (fence >= 0) {
            // The original handle is borrowed only during the callback.
            int copy = fcntl(fence, F_DUPFD_CLOEXEC, 0);
            if (copy < 0) return false;
            fds_[count_++] = copy;
        }
        mask_ |= bit;
        return true;
    }

    unsigned Mask() const { return mask_; }
    bool Complete(unsigned issued) const
    {
        return issued && issued <= limit && mask_ == (1u << issued) - 1;
    }

    // Caller has stopped accepting returns for this frame before entering.
    bool Wait(const panther::Deadline &deadline)
    {
        while (count_) {
            const int fd = fds_[--count_];
            bool signaled = deadline.Readable(fd, true);
            close(fd);
            if (!signaled) {
                Clear();
                return false;
            }
        }
        return true;
    }

    void Clear()
    {
        while (count_) close(fds_[--count_]);
        mask_ = 0;
    }

private:
    int fds_[limit]{};
    unsigned count_ = 0, mask_ = 0;
};
} // namespace nv12
