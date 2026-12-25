// The OHOS system image uses libc++ __h, the public SDK defaults to __n1.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <algorithm>
#include <cstdio>
#include <memory>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include "iremote_object.h"
#include "v1_0/icamera_host_vdi.h"
#include "metadata_utils.h"
#include "camera_device_ability_items.h"

namespace OHOS::VDI::Camera::V1_0 {
namespace {
struct Record {
    const char *id;
    uint8_t facing;
    int32_t angle;
    int32_t bounds[4];
};
#include "report.h"

bool SensorsPresent()
{
    for (auto name : {"lwis-sensor-nagual", "lwis-sensor-dokkaebi", "lwis-sensor-sandworm"}) {
        struct stat st {};
        if (lstat((std::string("/dev/") + name).c_str(), &st) != 0 || !S_ISCHR(st.st_mode)) {
            return false;
        }
        std::string path = std::string("/sys/class/lwis/") + name + "/dev";
        std::unique_ptr<FILE, decltype(&fclose)> file(fopen(path.c_str(), "r"), fclose);
        unsigned majorId, minorId;
        if (!file || fscanf(file.get(), "%u:%u", &majorId, &minorId) != 2 ||
            makedev(majorId, minorId) != st.st_rdev) {
            return false;
        }
    }
    return true;
}

class Host final : public ICameraHostVdi {
public:
    int32_t SetCallback(const sptr<ICameraHostVdiCallback> &cb) override
    {
        return cb ? METHOD_NOT_SUPPORTED : INVALID_ARGUMENT;
    }

    int32_t GetCameraIds(std::vector<std::string> &ids) override
    {
        ids.clear();
        if (SensorsPresent()) {
            for (const auto &record : records) {
                ids.emplace_back(record.id);
            }
        }
        return NO_ERROR;
    }

    int32_t GetCameraAbility(const std::string &id, std::vector<uint8_t> &out) override
    {
        out.clear();
        if (!SensorsPresent()) {
            return DEVICE_ERROR;
        }
        for (const auto &record : records) {
            if (id != record.id) {
                continue;
            }
            auto data = std::make_shared<OHOS::Camera::CameraMetadata>(5, 256);
            constexpr int32_t stream[] = {OHOS_CAMERA_FORMAT_YCBCR_420_888, 640, 480};
            if (!data->addEntry(OHOS_ABILITY_CAMERA_POSITION, &record.facing, 1) ||
                !data->addEntry(OHOS_SENSOR_ORIENTATION, &record.angle, 1) ||
                !data->addEntry(OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE, record.bounds, 4) ||
                !data->addEntry(OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, stream, 3) ||
                !data->addEntry(OHOS_STREAM_AVAILABLE_FORMATS, stream, 1) ||
                !OHOS::Camera::MetadataUtils::ConvertMetadataToVec(data, out) || out.empty()) {
                out.clear();
                return DEVICE_ERROR;
            }
            return NO_ERROR;
        }
        return INVALID_ARGUMENT;
    }

    int32_t OpenCamera(const std::string &, const sptr<ICameraDeviceVdiCallback> &,
        sptr<ICameraDeviceVdi> &device) override
    {
        device = nullptr;
        return METHOD_NOT_SUPPORTED;
    }

    int32_t SetFlashlight(const std::string &, bool) override { return METHOD_NOT_SUPPORTED; }
    int32_t CloseAllCameras() override { return NO_ERROR; }
};

int Create(HdfVdiBase *base)
{
    auto &host = reinterpret_cast<VdiWrapperCameraHost *>(base)->module;
    if (host != nullptr) {
        return HDF_FAILURE;
    }
    host = new (std::nothrow) Host();
    if (!host) {
        return HDF_FAILURE;
    }
    host->IncStrongRef(base);
    return HDF_SUCCESS;
}

int Destroy(HdfVdiBase *base)
{
    auto &host = reinterpret_cast<VdiWrapperCameraHost *>(base)->module;
    if (host) {
        host->DecStrongRef(base);
        host = nullptr;
    }
    return HDF_SUCCESS;
}
VdiWrapperCameraHost module = {{1, "CameraHostVdiImplement", Create, Destroy}, nullptr};
} // namespace
} // namespace OHOS::VDI::Camera::V1_0

HDF_VDI_INIT(OHOS::VDI::Camera::V1_0::module);
