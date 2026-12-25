#pragma once
namespace Preview = OHOS::VDI::Camera::V1_0;

struct StreamEvents final : Preview::IStreamOperatorVdiCallback {
    int32_t OnCaptureStarted(int32_t, const std::vector<int32_t> &) override { ++events; return 0; }
    int32_t OnCaptureEnded(int32_t, const std::vector<Preview::VdiCaptureEndedInfo> &) override
        { ++events; return 0; }
    int32_t OnCaptureError(int32_t, const std::vector<Preview::VdiCaptureErrorInfo> &) override
        { ++events; return 0; }
    int32_t OnFrameShutter(int32_t, const std::vector<int32_t> &, uint64_t) override
        { ++events; return 0; }
};

static int preview(const std::string &id, Preview::ICameraDeviceVdi *device,
    OHOS::sptr<Preview::IStreamOperatorVdi> &op)
{
    if (device->GetStreamOperator(new StreamEvents, op) || !op) return 51;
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
    if (op->ReleaseStreams({2}) != Preview::INVALID_ARGUMENT || op->ReleaseStreams({1})) return 57;
    printf("bridge configured=%s stream=1 size=640x480 max=%d released=1\n", id.c_str(), a.producerBufferCount_);
    return 0;
}
