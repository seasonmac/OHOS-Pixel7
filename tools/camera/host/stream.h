#pragma once
namespace Preview = OHOS::VDI::Camera::V1_0;

#ifdef HWL_PREVIEW
#include "../queue/loopback.h"
#endif
struct StreamEvents final : Preview::IStreamOperatorVdiCallback {
    unsigned stage = 0;
    uint64_t shutter = 0;
    int32_t OnCaptureStarted(int32_t c, const std::vector<int32_t> &ids) override {
        if (stage || c != 1 || ids != std::vector<int32_t>{1}) return -1;
        stage = 1;
        return 0;
    }
    int32_t OnFrameShutter(int32_t c, const std::vector<int32_t> &ids, uint64_t ns) override {
        if (stage != 1 || c != 1 || ids != std::vector<int32_t>{1} || !ns) return -1;
        stage = 2;
        shutter = ns;
        return 0;
    }
    int32_t OnCaptureEnded(int32_t c, const std::vector<Preview::VdiCaptureEndedInfo> &items) override {
        if (stage != 2 || c != 1 || items.size() != 1 || items[0].streamId_ != 1 ||
            items[0].frameCount_ != 1) return -1;
        stage = 3;
        return 0;
    }
    int32_t OnCaptureError(int32_t, const std::vector<Preview::VdiCaptureErrorInfo> &) override
        { ++events; return 0; }
};

static int preview(const std::string &id, Preview::ICameraDeviceVdi *device,
    OHOS::sptr<Preview::IStreamOperatorVdi> &op, bool capture)
{
    OHOS::sptr<StreamEvents> callback = new StreamEvents;
    if (device->GetStreamOperator(callback, op) || !op) return 51;
    Preview::VdiStreamInfo info {};
    info.streamId_ = 1;
    info.width_ = 640;
    info.height_ = 480;
    info.format_ = OHOS_CAMERA_FORMAT_YCBCR_420_888;
    info.intent_ = Preview::PREVIEW;
    auto invalid = info;
    invalid.width_++;
    Preview::VdiStreamSupportType support {};
    if (op->IsStreamsSupported(Preview::NORMAL, {}, {invalid}, support) ||
        support != Preview::NOT_SUPPORTED ||
        op->IsStreamsSupported(Preview::NORMAL, {}, {info}, support) ||
        support != Preview::RE_CONFIGURED_REQUIRED) return 52;
    if (op->CommitStreams(Preview::NORMAL, {}) != Preview::INVALID_ARGUMENT ||
        op->CreateStreams({info}) || op->CreateStreams({info}) != Preview::CAMERA_BUSY) return 53;
    int rc = op->CommitStreams(Preview::NORMAL, {});
    if (rc || op->CommitStreams(Preview::NORMAL, {}) != Preview::CAMERA_BUSY) return 54;
    std::vector<Preview::VdiStreamAttribute> attributes;
    if (op->GetStreamAttributes(attributes) || attributes.size() != 1) return 55;
    const auto &a = attributes.front();
    if (a.streamId_ != 1 || a.width_ != 640 || a.height_ != 480 ||
        a.overrideFormat_ != info.format_ || a.producerBufferCount_ < 1 ||
        a.producerBufferCount_ > 8) return 56;
    if (capture) {
#ifdef HWL_PREVIEW
        panther::PreviewLoopback loop;
        if (!loop.Open() || op->AttachBufferQueue(1, loop.Producer())) return 60;
        Preview::VdiCaptureInfo request {{1}, {}, true};
        int rc = op->Capture(1, request, false);
        if (rc || callback->stage != 3) {
            printf("capture failed rc=%d stage=%u\n", rc, callback->stage);
            return 61;
        }
        if (!loop.AcquireAndRelease()) return 65;
        if (loop.Timestamp() <= 0 || static_cast<uint64_t>(loop.Timestamp()) != callback->shutter) return 66;
        if (op->DetachBufferQueue(1)) return 62;
        printf("bridge queued=%s count=1 timestamp_ns=%llu returned=1\n", id.c_str(),
               static_cast<unsigned long long>(callback->shutter));
#else
        return 63;
#endif
    } else if (callback->stage) return 64;
    if (op->ReleaseStreams({2}) != Preview::INVALID_ARGUMENT || op->ReleaseStreams({1})) return 57;
    printf("bridge configured=%s stream=1 size=640x480 max=%d released=1\n", id.c_str(), a.producerBufferCount_);
    return 0;
}
