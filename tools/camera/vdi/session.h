#pragma once

#include <cstdint>
#include <mutex>
#include <utility>

namespace panther {
enum class Result { Ok, Invalid, Busy, Closed, Failed, Unsupported, Denied };

struct DeviceState {
    bool blocked = false;
    bool timestamps = false;
    bool onChange = false;
    uint64_t last = 0;

    bool ShouldNotify(uint64_t shutter)
    {
        if (blocked || !timestamps || !shutter || (onChange && shutter == last)) return false;
        last = shutter;
        return true;
    }
};

// CP2A owns a single HWL pipeline until device close. A logical release
// drops the stream ID but cannot reconfigure that same pipeline.
class Preview {
public:
    // HStreamOperator::InitDefaultColortSpace selects SRGB for NORMAL.
    // HStreamCommon::SetStreamInfo sends CM_SRGB_FULL and tunnel=true,
    // even before HStreamRepeat::AddDeferredSurface supplies a producer.
    static constexpr int32_t SrgbFull = 1 | (2 << 8) | (3 << 16) | (1 << 21);

    template<class Info>
    static bool Supports(const Info &info, bool preview = false)
    {
        const bool graphic = preview && (info.format_ == 24 || info.format_ == 25);
        const bool deferred = graphic && info.tunneledMode_ && !info.bufferQueue_;
        return info.streamId_ >= 0 && info.width_ == 640 && info.height_ == 480 &&
            (info.format_ == 2 || graphic) && info.intent_ == 0 &&
            (info.dataspace_ == 0 || (graphic && info.dataspace_ == SrgbFull)) &&
            ((!info.tunneledMode_ && !info.bufferQueue_) || deferred ||
             (preview && info.tunneledMode_ && info.bufferQueue_)) &&
            info.minFrameDuration_ == 0 && info.encodeType_ == 0;
    }

    Result Create(int32_t id)
    {
        if (id < 0) return Result::Invalid;
        if (id_ >= 0 || attempted_) return Result::Busy;
        id_ = id;
        return Result::Ok;
    }

    Result Commit(unsigned camera, bool (*configure)(unsigned, uint32_t &))
    {
        if (id_ < 0) return Result::Invalid;
        if (attempted_) return Result::Busy;
        attempted_ = true;
        uint32_t count = 0;
        if (!configure(camera, count) || !count || count > INT32_MAX) return Result::Failed;
        buffers_ = static_cast<int32_t>(count);
        return Result::Ok;
    }

    Result Attributes(int32_t &id, int32_t &buffers) const
    {
        if (buffers_ == 0) return Result::Invalid;
        id = id_;
        buffers = buffers_;
        return Result::Ok;
    }

    Result Release(int32_t id)
    {
        if (id < 0 || id != id_) return Result::Invalid;
        id_ = -1;
        buffers_ = 0;
        return Result::Ok;
    }

private:
    int32_t id_ = -1;
    int32_t buffers_ = 0;
    bool attempted_ = false;
};

// One worker socket, one in-flight transaction and at most one active device.
// A generation token prevents stale device destructors from closing a new owner.
template<class Callback, class StreamCallback = Callback>
class Session {
public:
    using Request = bool (*)(unsigned, unsigned);
    using Closing = void (*)(uint64_t);
    explicit Session(Request request, Closing closing = nullptr) : request_(request), closing_(closing) {}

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

    Result Bind(uint64_t token, const StreamCallback &callback)
    {
        if (!callback) return Result::Invalid;
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_ || token != generation_) return Result::Closed;
        if (stream_) return Result::Busy;
        stream_ = callback;
        return Result::Ok;
    }

    template<class Action>
    Result WithDevice(uint64_t token, Action action)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_ || token != generation_) return Result::Closed;
        return action(device_, active_);
    }

    template<class Action>
    Result WithPreview(uint64_t token, Action action)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_ || token != generation_ || !stream_) return Result::Closed;
        return action(preview_, id_);
    }

    template<class Action>
    Result WithCapture(uint64_t token, Action action)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_ || token != generation_ || !stream_) return Result::Closed;
        if (device_.blocked) return Result::Denied;
        return action(preview_, id_, stream_);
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
        Callback previous{};
        StreamCallback previousStream{};
        std::lock_guard<std::mutex> lock(mutex_);
        if (token && (!active_ || token != generation_)) {
            return Result::Closed;
        }
        if (!active_) {
            return Result::Ok;
        }
        // The worker tears down on socket shutdown. Never retry a failed
        // transaction on a potentially desynchronized channel.
        if (closing_) closing_(generation_);
        bool ok = request_(2, id_);
        preview_ = {};
        device_ = {};
        std::swap(previousStream, stream_);
        std::swap(previous, active_); // release callback after unlocking
        return ok ? Result::Ok : Result::Failed;
    }

    Request request_;
    Closing closing_;
    std::mutex mutex_;
    uint64_t generation_ = 0;
    unsigned id_ = 0;
    Callback active_{};
    StreamCallback stream_{};
    Preview preview_;
    DeviceState device_;
};
} // namespace panther
