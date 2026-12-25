#pragma once
namespace Preview = OHOS::VDI::Camera::V1_0;

#ifdef HWL_PREVIEW
#include "../queue/loopback.h"
#include "../bridge/preview.h"
#endif
struct StreamEvents final : Preview::IStreamOperatorVdiCallback {
    unsigned stage = 0;
    int32_t expected = 1;
    uint64_t shutter = 0;
    int32_t OnCaptureStarted(int32_t c, const std::vector<int32_t> &ids) override {
        if (stage || c != expected || ids != std::vector<int32_t>{1}) return -1;
        stage = 1;
        return 0;
    }
    int32_t OnFrameShutter(int32_t c, const std::vector<int32_t> &ids, uint64_t ns) override {
        if (stage != 1 || c != expected || ids != std::vector<int32_t>{1} || !ns) return -1;
        stage = 2;
        shutter = ns;
        return 0;
    }
    int32_t OnCaptureEnded(int32_t c, const std::vector<Preview::VdiCaptureEndedInfo> &items) override {
        if (stage != 2 || c != expected || items.size() != 1 || items[0].streamId_ != 1 ||
            items[0].frameCount_ != 1) return -1;
        stage = 3;
        return 0;
    }
    int32_t OnCaptureError(int32_t, const std::vector<Preview::VdiCaptureErrorInfo> &) override
        { ++events; return 0; }
};

static int preview(Preview::ICameraHostVdi *host, const std::string &id, Preview::ICameraDeviceVdi *device,
    OHOS::sptr<Preview::IStreamOperatorVdi> &op, unsigned frames, [[maybe_unused]] bool synthetic)
{
    OHOS::sptr<StreamEvents> callback = new StreamEvents;
    if (device->GetStreamOperator(callback, op) || !op) return 51;
    Preview::VdiStreamInfo info {};
    info.streamId_ = 1;
    info.width_ = 640;
    info.height_ = 480;
    info.format_ = OHOS_CAMERA_FORMAT_YCBCR_420_888;
    info.intent_ = Preview::PREVIEW;
#ifdef HWL_PREVIEW
    // CameraKit maps camera metadata to graphic pixel formats before CreateStreams.
    const bool nv21 = !synthetic || frames > 1;
    info.format_ = panther::nv12queue::PixelFormat(nv21);
    panther::PreviewLoopback loop;
    if (frames && !loop.Open()) return 60;
    // Exercise both OHOS queue lifecycles in the same dual-camera run.
    if (frames && id == "1") {
        info.tunneledMode_ = true;
        info.bufferQueue_ = loop.Producer();
    }
#endif
    // Match CameraKit's decoded device ability -> serialized mode setting.
    std::vector<uint8_t> raw, settings, other;
    std::shared_ptr<OHOS::Camera::CameraMetadata> ability;
    if (host->GetCameraAbility(id, raw) || raw.empty() ||
        host->GetCameraAbility(id == "0" ? "1" : "0", other) || other.empty()) return 70;
    OHOS::Camera::MetadataUtils::ConvertVecToMetadata(raw, ability);
    if (!ability || !OHOS::Camera::MetadataUtils::ConvertMetadataToVec(ability, settings) ||
        settings.empty()) return 71;
    auto truncated = settings;
    truncated.pop_back();
    auto invalid = info;
    invalid.width_++;
    Preview::VdiStreamSupportType support {};
    if (op->IsStreamsSupported(Preview::NORMAL, {}, {invalid}, support) ||
        support != Preview::NOT_SUPPORTED ||
        op->IsStreamsSupported(Preview::NORMAL, other, {info}, support) ||
        support != Preview::NOT_SUPPORTED ||
        op->IsStreamsSupported(Preview::NORMAL, settings, {info}, support) ||
        support != Preview::RE_CONFIGURED_REQUIRED) return 52;
    if (op->CommitStreams(Preview::NORMAL, {}) != Preview::INVALID_ARGUMENT ||
        op->CreateStreams({info}) || op->CreateStreams({info}) != Preview::CAMERA_BUSY) return 53;
    if (op->CommitStreams(Preview::NORMAL, truncated) != Preview::INVALID_ARGUMENT ||
        op->CommitStreams(Preview::NORMAL, other) != Preview::INVALID_ARGUMENT) return 72;
    int rc = op->CommitStreams(Preview::NORMAL, settings);
    if (rc || op->CommitStreams(Preview::NORMAL, {}) != Preview::CAMERA_BUSY) return 54;
    printf("mode_setting=%s bytes=%zu rejected=2\n", id.c_str(), settings.size());
    std::vector<Preview::VdiStreamAttribute> attributes;
    if (op->GetStreamAttributes(attributes) || attributes.size() != 1) return 55;
    const auto &a = attributes.front();
    if (a.streamId_ != 1 || a.width_ != 640 || a.height_ != 480 ||
        a.overrideFormat_ != info.format_ || a.producerBufferCount_ < 1 ||
        a.producerBufferCount_ > 8) return 56;
    if (frames) {
#ifdef HWL_PREVIEW
        if (!info.bufferQueue_ && op->AttachBufferQueue(1, loop.Producer())) return 60;
        if (op->AttachBufferQueue(1, loop.Producer()) != Preview::CAMERA_BUSY) return 68;
        if (op->ReleaseStreams({2}) != Preview::INVALID_ARGUMENT) return 69;
        Preview::VdiCaptureInfo request {{1}, {}, true};
        for (unsigned n = 0; n < frames; ++n) {
            callback->stage = 0;
            callback->expected = n + 1;
            int rc = op->Capture(callback->expected, request, false);
            if (rc || callback->stage != 3) {
                printf("capture failed rc=%d stage=%u\n", rc, callback->stage);
                return 61;
            }
            if (synthetic) {
                static uint8_t expected[panther::nv12queue::Bytes];
                memset(expected, 90 + (id == "1") + n, sizeof(expected));
                for (size_t j = 640 * 480; j < sizeof(expected); ++j) {
                    const bool u = (j % 2) == (nv21 ? 1 : 0);
                    expected[j] = u ? 41 + n : 187 - n;
                }
                if (!loop.AcquireAndRelease(expected, sizeof(expected), nv21)) return 65;
            } else if (!loop.AcquireAndRelease(nullptr, 0, nv21)) return 65;
            if (loop.Timestamp() <= 0 || static_cast<uint64_t>(loop.Timestamp()) != callback->shutter) return 66;
            printf("bridge queued=%s count=1 timestamp_ns=%llu returned=1\n", id.c_str(),
                   static_cast<unsigned long long>(callback->shutter));
        }
        if (synthetic && frames == panther::previewLimit &&
            op->Capture(frames + 1, request, false) != Preview::CAMERA_BUSY) return 67;
        if (!info.bufferQueue_ && op->DetachBufferQueue(1)) return 62;
        printf("queue_format=%s graphic=%d\n", id.c_str(), int(a.overrideFormat_));
        printf("queue_binding=%s mode=%s frames=%u\n", id.c_str(),
               info.bufferQueue_ ? "create" : "attach", frames);
#else
        return 63;
#endif
    } else if (callback->stage) return 64;
    if (op->ReleaseStreams({2}) != Preview::INVALID_ARGUMENT || op->ReleaseStreams({1})) return 57;
    printf("bridge configured=%s stream=1 size=640x480 max=%d released=1\n", id.c_str(), a.producerBufferCount_);
    return 0;
}
