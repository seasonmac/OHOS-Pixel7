#pragma once
#include "channel.h"
#include <cstring>

namespace panther {
// Consume the next command exactly once. The sampler's SIGURG may interrupt
// either poll or recv. Retries share one deadline, including between cameras.
enum class Command { Packet, Eof, Failed };
inline Command nextCommand(Packet &p, int fd = socketFd, int timeout = commandWaitMs)
{
    Deadline deadline(timeout);
    while (deadline.Readable(fd)) {
        uint8_t bytes[sizeof(Packet) + 1];
        auto n = recv(fd, bytes, sizeof(bytes), MSG_DONTWAIT);
        if (n < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (!n) return Command::Eof;
        if (n != sizeof(Packet)) return Command::Failed;
        std::memcpy(&p, bytes, sizeof(p));
        if (p.tag != magic || p.id > 1 || p.status || p.op < 1 || p.op > 4) return Command::Failed;
        return Command::Packet;
    }
    return Command::Failed;
}

inline bool sessionCommand(Packet &p, unsigned camera)
{
    return nextCommand(p) == Command::Packet && p.id == camera;
}

// Both CameraKit runs require two cameras, in order. In stream mode the
// app can stop after the first transfer. The host must still request Close.
class KitRun {
public:
#ifdef HWL_KIT_STREAM
    static constexpr unsigned minimum = 1, maximum = 120;
#else
    static constexpr unsigned minimum = 8, maximum = 8;
#endif
    bool Open(unsigned id)
    {
        if (open_ || id != next_ || next_ >= 2) return false;
        open_ = true;
        frames_ = 0;
        return true;
    }
    bool Delivered(unsigned id)
    {
        if (!open_ || id != next_ || frames_ >= maximum) return false;
        ++frames_;
        return true;
    }
    bool Close(unsigned id)
    {
        if (!open_ || id != next_ || frames_ < minimum || frames_ > maximum) return false;
        open_ = false;
        ++next_;
        return true;
    }
    bool Complete() const { return next_ == 2; }
private:
    unsigned next_ = 0, frames_ = 0;
    bool open_ = false;
};
}
