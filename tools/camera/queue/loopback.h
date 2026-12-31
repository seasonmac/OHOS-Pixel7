#pragma once
#include "preview_queue.h"
#include <atomic>
#include "ibuffer_consumer_listener.h"

namespace panther {
class PreviewLoopback {
    struct Listener final : OHOS::IBufferConsumerListener {
        std::atomic<unsigned> count{0};
        void OnBufferAvailable() override { ++count; }
    };
    OHOS::sptr<Listener> listener_;
    OHOS::sptr<OHOS::Surface> consumer_;
    OHOS::sptr<nv12queue::Producer> queue_;
    int64_t timestamp_ = 0;
public:
    PreviewLoopback() = default;
    PreviewLoopback(const PreviewLoopback &) = delete;
    PreviewLoopback &operator=(const PreviewLoopback &) = delete;
    ~PreviewLoopback() { if (consumer_) consumer_->UnregisterConsumerListener(); }
    bool Open()
    {
        if (consumer_) return false;
        auto surface = OHOS::Surface::CreateSurfaceAsConsumer("PantherPreview");
        if (!surface) return false;
        auto producer = surface->GetProducer();
        listener_ = new Listener;
        OHOS::sptr<OHOS::IBufferConsumerListener> listener = listener_;
        if (!producer || surface->RegisterConsumerListener(listener) != OHOS::GSERROR_OK) return false;
        queue_ = new nv12queue::Producer(producer);
        consumer_ = surface;
        return true;
    }
    OHOS::sptr<nv12queue::Producer> Producer() const { return queue_; }
    unsigned AvailableEvents() const { return listener_ ? listener_->count.load() : 0; }
    int64_t Timestamp() const { return timestamp_; }
    bool AcquireAndRelease(const uint8_t *expected = nullptr, size_t bytes = 0, bool nv21 = false)
    {
        using namespace nv12queue;
        if (!consumer_ || bytes != (expected ? Bytes : 0)) return false;
        Buffer buffer;
        int fence = -1;
        OHOS::Rect damage {};
        int64_t stamp = 0;
        if (consumer_->AcquireBuffer(buffer, fence, stamp, damage) != OHOS::GSERROR_OK || !buffer) {
            if (fence >= 0) close(fence);
            return false;
        }
        Layout layout {};
        bool ok = WaitAndClose(fence) && stamp > timestamp_ && Describe(buffer, layout, nv21) &&
            (!expected || Transfer(buffer, layout, expected, true));
        if (consumer_->ReleaseBuffer(buffer, -1) != OHOS::GSERROR_OK || !ok) return false;
        timestamp_ = stamp;
        return true;
    }
};
} // namespace panther
