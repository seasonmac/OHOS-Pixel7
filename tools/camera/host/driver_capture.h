#pragma once
#include "../queue/loopback.h"

// Local endpoint of the installed StreamOperatorCallbackProxy. Decode only
// the three synchronous callbacks expected for the single preview request.
class DriverEvents final : public OHOS::IPCObjectStub {
public:
    DriverEvents() : IPCObjectStub(Cam::IStreamOperatorCallback::GetDescriptor()) {}
    unsigned stage = 0;
    uint64_t stamp = 0;

    int OnRemoteRequest(uint32_t code, MessageParcel &data, MessageParcel &, OHOS::MessageOption &) override
    {
        if (data.ReadInterfaceToken() != Cam::IStreamOperatorCallback::GetDescriptor() ||
            data.ReadInt32() != 11 || data.ReadUint32() != 1) return -1;
        if (stage == 0 && code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_CAPTURE_STARTED) {
            if (data.ReadInt32() != 1) return -1;
        } else if (stage == 1 && code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_FRAME_SHUTTER) {
            if (data.ReadInt32() != 1 || !data.ReadUint64(stamp) || !stamp) return -1;
        } else if (stage == 2 && code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_CAPTURE_ENDED) {
            Cam::CaptureEndedInfo item {};
            auto *raw = data.ReadUnpadBuffer(sizeof(item));
            if (!raw) return -1;
            memcpy(&item, raw, sizeof(item));
            if (item.streamId_ != 1 || item.frameCount_ != 1) return -1;
        } else {
            return -1;
        }
        ++stage;
        return 0;
    }
};

static int captureRemote(const Remote &stream, DriverEvents &events, unsigned index, bool real)
{
    constexpr int32_t streamId = 1;
    const auto token = Cam::IStreamOperator::GetDescriptor();
    panther::PreviewLoopback loop;
    MessageParcel attach, attached;
    if (!loop.Open() || !attach.WriteInterfaceToken(token) || !attach.WriteInt32(streamId) ||
        !attach.WriteStrongParcelable(loop.Producer()) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_ATTACH_BUFFER_QUEUE, attach, attached)) return 114;

    // V1_0 CaptureInfo: one stream ID, empty settings, shutter enabled.
    MessageParcel data, reply;
    int rc = 0;
    if (!data.WriteInterfaceToken(token) || !data.WriteInt32(11) || !data.WriteUint32(1) ||
        !data.WriteUnpadBuffer(&streamId, sizeof(streamId)) || !data.WriteUint32(0) ||
        !data.WriteBool(true) || !data.WriteBool(false) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_CAPTURE, data, reply)) {
        rc = 115;
    } else if (events.stage != 3 || !events.stamp || (!real && events.stamp != 1000000000ULL + index)) {
        rc = 116;
    } else if (real) {
        // Validate queue layout, fence and timestamp only. No CPU readback.
        if (!loop.AcquireAndRelease(nullptr, 0, true) ||
            loop.Timestamp() != static_cast<int64_t>(events.stamp) || loop.AvailableEvents() != 1) rc = 117;
    } else {
        static uint8_t expected[panther::nv12queue::Bytes];
        memset(expected, 90 + index, 640 * 480);
        // Synthetic worker supplies NV12; the negotiated Graphic format is NV21.
        for (size_t offset = 640 * 480; offset < sizeof(expected); offset += 2) {
            expected[offset] = 187;
            expected[offset + 1] = 41;
        }
        if (!loop.AcquireAndRelease(expected, sizeof(expected), true) ||
            loop.Timestamp() != static_cast<int64_t>(events.stamp) || loop.AvailableEvents() != 1) rc = 117;
    }
    MessageParcel detach, detached;
    if (!detach.WriteInterfaceToken(token) || !detach.WriteInt32(streamId) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_DETACH_BUFFER_QUEUE, detach, detached)) return 118;
    if (!rc && real) {
        printf("driver_cp2a=%u callbacks=3 surface_events=1 timestamp_ns=%llu returned=1 detached=1\n",
            index, static_cast<unsigned long long>(events.stamp));
    } else if (!rc) printf("driver_capture=%u callbacks=3 surface_events=1 nv21=matched returned=1 detached=1\n", index);
    return rc;
}
