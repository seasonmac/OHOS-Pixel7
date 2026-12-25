#pragma once
#include <ipc_object_stub.h>

// Mirror generated V1_0 parcel layouts. The host routes through HDF Dispatch,
// then the real device and stream stubs are called via their returned objects.
using Remote = OHOS::sptr<OHOS::IRemoteObject>;

static bool sendCommand(const Remote &remote, uint32_t code, MessageParcel &data, MessageParcel &reply)
{
    OHOS::MessageOption option(OHOS::MessageOption::TF_SYNC);
    int rc = remote->SendRequest(code, data, reply, option);
    printf("driver_command=%u rc=%d\n", code, rc);
    return rc == 0;
}

#ifdef HWL_PREVIEW
#include "driver_capture.h"
#endif

static bool streamInfo(MessageParcel &data, int32_t format)
{
    // StreamInfoBlockMarshalling, including the null BufferProducerSequenceable
    // for a stream configured before a producer is attached.
    return data.WriteUint32(1) && data.WriteInt32(1) && data.WriteInt32(640) &&
        data.WriteInt32(480) && data.WriteInt32(format) && data.WriteInt32(0) &&
        data.WriteUint64(Cam::PREVIEW) && data.WriteBool(false) && data.WriteInt32(0) &&
        data.WriteInt32(0) && data.WriteUint64(Cam::ENCODE_TYPE_NULL);
}

static int configureRemote(const Remote &device, const uint8_t *ability, uint32_t size, int captureIndex, bool real, bool repeat, int32_t &maximum)
{
    auto deviceToken = Cam::ICameraDevice::GetDescriptor();
    auto streamToken = Cam::IStreamOperator::GetDescriptor();
#ifdef HWL_PREVIEW
    OHOS::sptr<DriverEvents> events = new DriverEvents();
    Remote callback = events;
#else
    if (captureIndex >= 0 || repeat) return 113;
    Remote callback = new OHOS::IPCObjectStub(Cam::IStreamOperatorCallback::GetDescriptor());
#endif
    MessageParcel get, result;
    if (!get.WriteInterfaceToken(deviceToken) || !get.WriteRemoteObject(callback) ||
        !sendCommand(device, Cam::CMD_CAMERA_DEVICE_GET_STREAM_OPERATOR, get, result)) return 103;
    auto stream = result.ReadRemoteObject();
    if (!stream) return 104;
#ifdef HWL_DRIVER_BINDER
    if (cameraProxy && (!device->IsProxyObject() || !stream->IsProxyObject())) return 121;
    if (cameraProxy) printf("remote_device=1 remote_stream=1 index=%d\n", captureIndex);
#endif
#ifdef HWL_PREVIEW
    constexpr int32_t format = OHOS::GRAPHIC_PIXEL_FMT_YCRCB_420_SP;
#else
    constexpr int32_t format = OHOS_CAMERA_FORMAT_YCBCR_420_888;
#endif
    auto mode = [&](MessageParcel &parcel) {
        return parcel.WriteInterfaceToken(streamToken) && parcel.WriteUint64(Cam::NORMAL) &&
            parcel.WriteUint32(size) && parcel.WriteUnpadBuffer(ability, size);
    };
    MessageParcel check, supported;
    uint64_t support = 0;
    if (!mode(check) || !streamInfo(check, format) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_IS_STREAMS_SUPPORTED, check, supported) ||
        !supported.ReadUint64(support) || support != Cam::RE_CONFIGURED_REQUIRED) return 105;
    MessageParcel create, created;
    if (!create.WriteInterfaceToken(streamToken) || !streamInfo(create, format) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_CREATE_STREAMS, create, created)) return 106;
    MessageParcel commit, committed, attrs, values;
    int rc = 0;
    if (!mode(commit) || !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_COMMIT_STREAMS, commit, committed)) {
        rc = 107;
    } else if (!attrs.WriteInterfaceToken(streamToken) || !attrs.WriteBool(false) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_GET_STREAM_ATTRIBUTES, attrs, values) ||
        values.ReadUint32() != 1) {
        rc = 108;
    } else {
        Cam::StreamAttribute attr {};
        auto *bytes = values.ReadUnpadBuffer(sizeof(attr));
        if (bytes) memcpy(&attr, bytes, sizeof(attr));
        if (!bytes || attr.streamId_ != 1 || attr.width_ != 640 || attr.height_ != 480 ||
            attr.overrideFormat_ != format || attr.producerBufferCount_ < 1 || attr.producerBufferCount_ > 8 ||
            (!real && attr.producerBufferCount_ != 4)) rc = 109;
        maximum = attr.producerBufferCount_;
    }
#ifdef HWL_PREVIEW
    if (!rc && captureIndex >= 0) rc = captureRemote(stream, *events, captureIndex, real, repeat);
#endif
    MessageParcel release, released;
    const int32_t id = 1;
    if (!release.WriteInterfaceToken(streamToken) || !release.WriteUint32(1) ||
        !release.WriteUnpadBuffer(&id, sizeof(id)) ||
        !sendCommand(stream, Cam::CMD_STREAM_OPERATOR_RELEASE_STREAMS, release, released)) return 110;
    return rc;
}

static int openRemote(HdfDeviceObject &host, const char *id, const uint8_t *ability, uint32_t size, int captureIndex, bool real, bool repeat)
{
    Remote callback = new OHOS::IPCObjectStub(Cam::ICameraDeviceCallback::GetDescriptor());
    MessageParcel data, reply;
    if (!data.WriteInterfaceToken(Cam::ICameraHost::GetDescriptor()) || !data.WriteCString(id) ||
        !data.WriteRemoteObject(callback) || !dispatch(host, Cam::CMD_CAMERA_HOST_OPEN_CAMERA, data, reply)) return 101;
    auto device = reply.ReadRemoteObject();
    if (!device) return 102;
    int32_t maximum = 0;
    const int rc = configureRemote(device, ability, size, captureIndex, real, repeat, maximum);
    MessageParcel close, closed;
    if (!close.WriteInterfaceToken(Cam::ICameraDevice::GetDescriptor()) ||
        !sendCommand(device, Cam::CMD_CAMERA_DEVICE_CLOSE, close, closed)) return 111;
    if (!rc) printf("driver_config=%s stream=1 size=640x480 max=%d released=1 closed=1\n", id, maximum);
    return rc;
}
