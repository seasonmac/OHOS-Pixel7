#pragma once

#include <mutex>
#include <utility>

namespace panther {
enum class Sensors { Present, Absent, Unknown };

// CameraHostServiceCallback owns a strong host reference. Keep it in the
// loader's slot, never on the host object itself. Destructors may reenter.
template<class Callback>
class CallbackState {
public:
    bool Register(Callback cb)
    {
        if (!cb) {
            return false;
        }
        std::lock_guard<std::mutex> lock(mutex_);
        std::swap(cb, callback_);
        return true;
    }

    void Enumerated()
    {
        std::lock_guard<std::mutex> lock(mutex_);
        enumerated_ = true;
    }

    Callback Observe(Sensors status)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (status != Sensors::Absent || !enumerated_) {
            return {};
        }
        enumerated_ = false;
        return callback_;
    }

    void Reset()
    {
        Callback previous;
        std::lock_guard<std::mutex> lock(mutex_);
        std::swap(callback_, previous);
        enumerated_ = false;
    }

private:
    std::mutex mutex_;
    Callback callback_;
    bool enumerated_ = false;
};
} // namespace panther
