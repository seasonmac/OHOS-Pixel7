#pragma once
#include <ipc_object_stub.h>
#include "v1_0/icamera_host_callback.h"

// HCameraHostManager::CameraHostInfo::Init installs a callback before the
// first GetCameraIds. The probe is a client, never a source of status events.
class HostStatusClient final : public OHOS::IPCObjectStub {
public:
    HostStatusClient() : IPCObjectStub(Cam::ICameraHostCallback::GetDescriptor()) {}

    int OnRemoteRequest(uint32_t code, MessageParcel &data, MessageParcel &reply, OHOS::MessageOption &) override
    {
        if (data.ReadInterfaceToken() != Cam::ICameraHostCallback::GetDescriptor()) return -1;
        if (code == Cam::CMD_CAMERA_HOST_CALLBACK_GET_VERSION)
            return reply.WriteUint32(1) && reply.WriteUint32(0) ? 0 : -1;
        if (code != Cam::CMD_CAMERA_HOST_CALLBACK_ON_CAMERA_STATUS) return -1;
        const char *id = data.ReadCString();
        uint64_t status;
        if (!id || (strcmp(id, "lcam001") && strcmp(id, "lcam002")) ||
            !data.ReadUint64(status) || (status != Cam::AVAILABLE && status != Cam::UN_AVAILABLE)) return -1;
        printf("host_status=%s value=%llu\n", id, static_cast<unsigned long long>(status));
        return 0;
    }
};

static bool initializeHost(HdfDeviceObject &device)
{
    // Unlike the vector-returning commands neither parcel has a memory flag.
    const auto token = Cam::ICameraHost::GetDescriptor();
    MessageParcel query, version, install, reply;
    uint32_t majorVersion, minorVersion;
    if (!query.WriteInterfaceToken(token) || !dispatch(device, Cam::CMD_CAMERA_HOST_GET_VERSION, query, version) ||
        !version.ReadUint32(majorVersion) || !version.ReadUint32(minorVersion) ||
        majorVersion != 1 || minorVersion != 0) return false;
    OHOS::sptr<HostStatusClient> client = new HostStatusClient();
    if (!install.WriteInterfaceToken(token) || !install.WriteRemoteObject(client) ||
        !dispatch(device, Cam::CMD_CAMERA_HOST_SET_CALLBACK, install, reply)) return false;
    printf("host_version=%u.%u callback=1\n", majorVersion, minorVersion);
    return true;
}
