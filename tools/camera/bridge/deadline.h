#pragma once

#include <cerrno>
#include <cstdint>
#include <poll.h>
#include <time.h>

namespace panther {
// HWL's stack sampler interrupts the factory thread with SIGURG. A retry
// after EINTR must not give each signal or each fence a fresh timeout.
class Deadline {
public:
    explicit Deadline(int milliseconds) : end_(Now() + milliseconds) {}

    int Remaining() const
    {
        const int64_t left = end_ - Now();
        return left > 0 ? static_cast<int>(left) : 0;
    }

    bool Readable(int fd, bool fence = false) const
    {
        pollfd item{fd, POLLIN, 0};
        while (fd >= 0) {
            int left = Remaining();
            if (!left) return false;
            const int rc = poll(&item, 1, left);
            if (rc < 0 && errno == EINTR) continue;
            return rc == 1 && (fence ? item.revents == POLLIN : (item.revents & POLLIN) != 0);
        }
        return false;
    }

private:
    static int64_t Now()
    {
        timespec t{};
        clock_gettime(CLOCK_MONOTONIC, &t);
        return static_cast<int64_t>(t.tv_sec) * 1000 + t.tv_nsec / 1000000;
    }
    const int64_t end_;
};
} // namespace panther
