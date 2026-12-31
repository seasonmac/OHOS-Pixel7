#pragma once
#include "session.h"
#include <condition_variable>
#include <functional>
#include <pthread.h>

namespace panther {
// One worker per loaded module. Callback code can reenter Cancel or Close;
// only the loader joins, never an API invoked by a camera callback.
class Repeater {
public:
    using Work = std::function<void()>;
    ~Repeater() { Shutdown(); }

    Result Start(uint64_t token, int32_t capture, Work work)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (active_ || stopping_) return Result::Busy;
        if (!token || capture < 0 || !work) return Result::Invalid;
        if (!running_) {
            if (pthread_create(&thread_, nullptr, Run, this)) return Result::Failed;
            running_ = true;
        }
        active_ = true;
        cancelled_ = stopPending_ = false;
        token_ = token;
        capture_ = capture;
        work_.swap(work);
        ready_.notify_one();
        return Result::Ok;
    }

    bool Active(uint64_t token)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        return active_ && token == token_;
    }

    Result Cancel(uint64_t token, int32_t capture)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (token != token_ || capture != capture_ || cancelled_ ||
            (!active_ && !stopPending_)) return Result::Invalid;
        stopPending_ = false;
        cancelled_ = true;
        return Result::Ok;
    }

    void Closing(uint64_t token)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (token_ == token) {
            stopPending_ = false;
            if (active_) cancelled_ = true;
        }
    }

    bool Cancelled()
    {
        std::lock_guard<std::mutex> lock(mutex_);
        return cancelled_;
    }

    // Called by the worker before the terminal callback. A new request may
    // queue from that callback but cannot execute until the callback returns.
    void Finished(bool completedPreview)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        // HStreamRepeat::OnFrameEnded preserves the capture ID. StopStream
        // still calls CancelCapture once after our bounded preview has ended.
        stopPending_ = completedPreview && !cancelled_;
        active_ = false;
    }

    bool Shutdown()
    {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (!running_) return true;
            if (stopping_ || pthread_equal(thread_, pthread_self())) return false;
            stopPending_ = false;
            stopping_ = cancelled_ = true;
            ready_.notify_one();
        }
        if (pthread_join(thread_, nullptr)) return false;
        std::lock_guard<std::mutex> lock(mutex_);
        running_ = stopping_ = false;
        return true;
    }

private:
    static void *Run(void *ptr)
    {
        auto &self = *static_cast<Repeater *>(ptr);
        for (;;) {
            Work work;
            {
                std::unique_lock<std::mutex> lock(self.mutex_);
                self.ready_.wait(lock, [&] { return self.stopping_ || self.work_; });
                if (!self.work_) return nullptr;
                self.work_.swap(work);
            }
            work();
        }
    }

    std::mutex mutex_;
    std::condition_variable ready_;
    pthread_t thread_{};
    Work work_;
    uint64_t token_ = 0;
    int32_t capture_ = -1;
    bool stopPending_ = false;
    bool running_ = false, active_ = false, cancelled_ = false, stopping_ = false;
};
} // namespace panther
