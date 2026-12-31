#pragma once
#include <atomic>
#include "../queue/loopback.h"
#include "../bridge/preview.h"

// Decode the installed StreamOperatorCallbackProxy's V1_0 parcels. Only the
// repeating path must drain Surface during the callback to avoid backpressure.
class DriverEvents final : public OHOS::IPCObjectStub {
public:
    DriverEvents() : IPCObjectStub(Cam::IStreamOperatorCallback::GetDescriptor()) {}
    panther::PreviewLoopback loop;
    unsigned index = 0, total = 0;
    bool real = false, repeat = false;
    uint64_t stamp = 0;

    bool Consume()
    {
        if (real) {
            // Validate queue layout, fence and timestamp only. No CPU readback.
            if (!loop.AcquireAndRelease(nullptr, 0, true)) return false;
        } else {
            if (stamp != 1000000000ULL + index * (repeat ? panther::previewLimit : 1) + total) return false;
            static uint8_t expected[panther::nv12queue::Bytes];
            memset(expected, 90 + index + total, 640 * 480);
            for (size_t offset = 640 * 480; offset < sizeof(expected); offset += 2) {
                expected[offset] = 187 - total;
                expected[offset + 1] = 41 + total;
            }
            if (!loop.AcquireAndRelease(expected, sizeof(expected), true)) return false;
        }
        if (loop.Timestamp() != static_cast<int64_t>(stamp) || loop.AvailableEvents() != total + 1) return false;
        ++total;
        return true;
    }

    int OnRemoteRequest(uint32_t code, MessageParcel &data, MessageParcel &, OHOS::MessageOption &) override
    {
#ifdef HWL_DRIVER_BINDER
        if (cameraProxy) printf("remote_event=%u sender=%d\n", code, OHOS::IPCSkeleton::GetCallingUid());
#endif
        if (data.ReadInterfaceToken() != Cam::IStreamOperatorCallback::GetDescriptor() ||
            data.ReadInt32() != capture || data.ReadUint32() != 1 || terminal.load()) return -1;
        if (code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_CAPTURE_ERROR) {
            terminal.store(-1);
            return 0;
        }
        if (!started && code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_CAPTURE_STARTED) {
            if (data.ReadInt32() != 1) return -1;
            started = true;
        } else if (started && code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_FRAME_SHUTTER) {
            uint64_t ns;
            if (data.ReadInt32() != 1 || !data.ReadUint64(ns) || ns <= stamp || current >= target) return -1;
            stamp = ns;
            ++current;
            if (!repeat) return 0;
            if (!Consume()) return -1;
            printf("driver_%s_frame=%u index=%u timestamp_ns=%llu returned=1\n",
                real ? "cp2a" : "synthetic", index, total, static_cast<unsigned long long>(stamp));
            if (current == target && total < panther::previewLimit) {
                MessageParcel cancel, reply;
                if (!cancel.WriteInterfaceToken(Cam::IStreamOperator::GetDescriptor()) ||
                    !cancel.WriteInt32(capture) ||
                    !sendCommand(*stream, Cam::CMD_STREAM_OPERATOR_CANCEL_CAPTURE, cancel, reply)) return -1;
            }
        } else if (started && code == Cam::CMD_STREAM_OPERATOR_CALLBACK_ON_CAPTURE_ENDED) {
            Cam::CaptureEndedInfo item {};
            auto *raw = data.ReadUnpadBuffer(sizeof(item));
            if (raw) memcpy(&item, raw, sizeof(item));
            bool ok = raw && item.streamId_ == 1 && item.frameCount_ == target && current == target;
            terminal.store(ok ? 1 : -1);
            return ok ? 0 : -1;
        } else return -1;
        return 0;
    }

    int Submit(const Remote &op, int id, int count)
    {
        stream = &op; // caller retains the stream through the terminal callback
        capture = id;
        target = count;
        current = 0;
        started = false;
        terminal.store(0);
        constexpr int32_t streamId = 1;
        MessageParcel data, reply;
        if (!data.WriteInterfaceToken(Cam::IStreamOperator::GetDescriptor()) ||
            !data.WriteInt32(id) || !data.WriteUint32(1) ||
            !data.WriteUnpadBuffer(&streamId, sizeof(streamId)) || !data.WriteUint32(0) ||
            !data.WriteBool(true) || !data.WriteBool(repeat)) return 115;
        if (!repeat) {
            if (!sendCommand(op, Cam::CMD_STREAM_OPERATOR_CAPTURE, data, reply)) return 115;
            if (terminal.load() != 1) return 116;
            return Consume() ? 0 : 117;
        }
        // An asynchronous callback may precede SendRequest's return. Record
        // the two boundaries instead of assuming an order for that race.
        printf("driver_repeat_begin=%u capture=%d\n", index, id);
        OHOS::MessageOption option(OHOS::MessageOption::TF_SYNC);
        if (op->SendRequest(Cam::CMD_STREAM_OPERATOR_CAPTURE, data, reply, option)) return 115;
        for (int i = 0; i < 6000 && !terminal.load(); ++i) usleep(10000);
        if (!terminal.load()) _exit(119); // don't unload an active callback
        if (terminal.load() != 1) return 116;
        printf("driver_repeat_end=%u capture=%d frames=%d rc=0\n", index, id, count);
        return 0;
    }
private:
    const Remote *stream = nullptr;
    int capture = 0, target = 0, current = 0;
    bool started = false;
    std::atomic<int> terminal {0};
};

static int captureRemote(const Remote &stream, DriverEvents &events, unsigned index, bool real, bool repeat)
{
    constexpr int32_t streamId = 1;
    const auto token = Cam::IStreamOperator::GetDescriptor();
    events.index = index;
    events.real = real;
    events.repeat = repeat;
    MessageParcel attach, attached;
    if (!events.loop.Open() || !attach.WriteInterfaceToken(token) || !attach.WriteInt32(streamId) ||
        !attach.WriteStrongParcelable(events.loop.Producer()) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_ATTACH_BUFFER_QUEUE, attach, attached)) return 114;
    int rc = events.Submit(stream, 11, repeat ? (index ? panther::previewLimit : 3) : 1);
    if (!rc && repeat && !index) rc = events.Submit(stream, 12, panther::previewLimit - 3);
    MessageParcel detach, detached;
    if (!detach.WriteInterfaceToken(token) || !detach.WriteInt32(streamId) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_DETACH_BUFFER_QUEUE, detach, detached)) return 118;
    if (!rc && repeat) {
        printf("driver_%s_repeat=%u surface_events=%u returned=%u detached=1\n",
            real ? "cp2a" : "synthetic", index, events.loop.AvailableEvents(), events.total);
    } else if (!rc && real) {
        printf("driver_cp2a=%u callbacks=3 surface_events=1 timestamp_ns=%llu returned=1 detached=1\n",
            index, static_cast<unsigned long long>(events.stamp));
    } else if (!rc) printf("driver_capture=%u callbacks=3 surface_events=1 nv21=matched returned=1 detached=1\n", index);
    return rc;
}
