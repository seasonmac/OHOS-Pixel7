// In-process HDI dispatch using the installed camera driver's real Bind entry.
#include <dlfcn.h>
#include <hdf_device_desc.h>
#include <hdf_sbuf_ipc.h>
#include <message_parcel.h>
#include "v1_0/icamera_host.h"

namespace Cam = OHOS::HDI::Camera::V1_0;
using OHOS::MessageParcel;
#ifdef HWL_DRIVER_BINDER
#include <ipc_skeleton.h>
#include <sys/socket.h>
static OHOS::sptr<OHOS::IRemoteObject> cameraProxy;
#endif

static bool dispatch(HdfDeviceObject &device, int code, MessageParcel &data, MessageParcel &reply)
{
#ifdef HWL_DRIVER_BINDER
    if (cameraProxy) {
        OHOS::MessageOption option;
        return cameraProxy->SendRequest(code, data, reply, option) == 0;
    }
#endif
    HdfDeviceIoClient client {};
    client.device = &device;
    auto *input = ParcelToSbuf(&data);
    auto *output = ParcelToSbuf(&reply);
    int rc = input && output ? device.service->Dispatch(&client, code, input, output) : -1;
    if (input) HdfSbufRecycle(input);
    if (output) HdfSbufRecycle(output);
    printf("dispatch=%d rc=%d\n", code, rc);
    return !rc;
}

static bool request(HdfDeviceObject &device, int code, const char *id, MessageParcel &reply)
{
    MessageParcel data;
    if (!data.WriteInterfaceToken(Cam::ICameraHost::GetDescriptor()) || !data.WriteBool(false) ||
        (id && !data.WriteCString(id))) return false;
    return dispatch(device, code, data, reply);
}

#include "driver_config.h"

static int enumerate(HdfDeviceObject &device, bool configure, unsigned capture, bool real)
{
    MessageParcel ids;
    if (!request(device, Cam::CMD_CAMERA_HOST_GET_CAMERA_IDS, nullptr, ids) || ids.ReadUint32() != 2) return 25;
    for (unsigned i = 0; i < 2; ++i) {
        const char *id = ids.ReadCString();
        if (!id || std::string(id) != (i ? "lcam002" : "lcam001")) return 26;
        MessageParcel reply;
        if (!request(device, Cam::CMD_CAMERA_HOST_GET_CAMERA_ABILITY, id, reply)) return 27;
        auto size = reply.ReadUint32();
        if (!size || size > 65536) return 28;
        auto *ptr = static_cast<const uint8_t *>(reply.ReadUnpadBuffer(size));
        if (!ptr || !validate(std::to_string(i), std::vector<uint8_t>(ptr, ptr + size))) return 29;
        if (configure) {
            int rc = openRemote(device, id, ptr, size, capture ? int(i) : -1, real, capture > 1);
            if (rc) return rc;
        }
        printf("driver_id=%s tags=9 bytes=%u\n", id, size);
    }
    return 0;
}

#ifdef HWL_DRIVER_BINDER
#include "host_init.h"
#include "private_ipc.h"
#endif

#ifdef HWL_ENUM_HOST
#include "enum_host.h"
#endif

static int driverProbe(bool configure = false, unsigned capture = 0, bool real = false)
{
    if (unshare(CLONE_NEWNS) || mount(nullptr, "/", nullptr, MS_REC | MS_PRIVATE, nullptr)) return 20;
    constexpr char cfg[] = "/vendor/etc/hdfconfig/camera_host_config.hcb";
    if (mount("tmpfs", "/vendor/etc/hdfconfig", "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "mode=0755,size=1m")) return 21;
    int fd = open(cfg, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0 || close(fd) || mount("camera_host_config.hcb", cfg, nullptr, MS_BIND, nullptr) ||
        mount(nullptr, cfg, nullptr, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC, nullptr)) return 22;
    auto *lib = dlopen("/vendor/lib64/libcamera_host_service_1.0.z.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { puts(dlerror()); return 23; }
    auto **entry = reinterpret_cast<HdfDriverEntry **>(dlsym(lib, "driverDesc"));
    if (!entry || !*entry || !(*entry)->Bind || !(*entry)->Release || isolate()) return 24;
#ifdef HWL_ENUM_HOST
    return enumHost(**entry);
#endif
    HdfDeviceObject device {};
    int rc = (*entry)->Bind(&device);
    printf("driver_bind=%d\n", rc);
    if (rc || !device.service || !device.service->Dispatch) return 30;
#ifdef HWL_DRIVER_BINDER
    if (privateServer) rc = serveCamera(device);
    else
#endif
    rc = enumerate(device, configure, capture, real);
    (*entry)->Release(&device);
    if (!rc) puts("DRIVER_OK cameras=2 released=1");
    return rc;
}
