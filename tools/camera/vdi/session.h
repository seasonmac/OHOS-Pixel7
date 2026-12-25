#pragma once

#include <cstdint>
#include <mutex>
#include <utility>

namespace panther {
enum class Result { Ok, Invalid, Busy, Closed, Failed };

// One worker socket, one in-flight transaction and at most one active device.
// A generation token prevents stale device destructors from closing a new owner.
template<class Callback>
class Session {
public:
    using Request = bool (*)(unsigned, unsigned);
    explicit Session(Request request) : request_(request) {}

    Result Open(unsigned id, const Callback &callback, uint64_t &token)
    {
        if (!callback || id > 1) {
            return Result::Invalid;
        }
        std::lock_guard<std::mutex> lock(mutex_);
        if (active_) {
            return Result::Busy;
        }
        if (!request_(1, id)) {
            return Result::Failed;
        }
        if (++generation_ == 0) {
            ++generation_;
        }
        id_ = id;
        active_ = callback;
        token = generation_;
        return Result::Ok;
    }

    Result Close(uint64_t token)
    {
        return token ? Finish(token) : Result::Closed;
    }

    Result CloseAll()
    {
        return Finish(0);
    }

private:
    Result Finish(uint64_t token)
    {
        Callback previous;
        std::lock_guard<std::mutex> lock(mutex_);
        if (token && (!active_ || token != generation_)) {
            return Result::Closed;
        }
        if (!active_) {
            return Result::Ok;
        }
        // The worker tears down on socket shutdown. Never retry a failed
        // transaction on a potentially desynchronized channel.
        bool ok = request_(2, id_);
        std::swap(previous, active_); // release callback after unlocking
        return ok ? Result::Ok : Result::Failed;
    }

    Request request_;
    std::mutex mutex_;
    uint64_t generation_ = 0;
    unsigned id_ = 0;
    Callback active_;
};
} // namespace panther
