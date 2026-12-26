// The OHOS system image uses libc++ __h, the public SDK defaults to __n1.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <unistd.h>
#include "callback_state.h"
#if defined(HWL_ENUM_ONLY) && defined(HWL_PREVIEW)
#error "Enumeration-only builds cannot include preview"
#endif
#ifdef HWL_KIT_STREAM
extern "C" const unsigned pantherCameraKitStream = 1;
#endif
#ifdef HWL_KIT_CP2A
extern "C" const unsigned pantherCameraKitCp2a = 1;
#elif defined(HWL_KIT_SYNTH)
extern "C" const unsigned pantherCameraKitSynthetic = 1;
#endif
#ifdef HWL_ENUM_ONLY
extern "C" const unsigned pantherCameraEnumerationOnly = 1;
#else
#include "session.h"
#include "../bridge/channel.h"
#endif
#include <memory>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include "iremote_object.h"
#include "v1_0/icamera_host_vdi.h"
#include "metadata_utils.h"
#include "camera_device_ability_items.h"
#ifdef HWL_PREVIEW
#include "repeat.h"
#include "../bridge/preview.h"
#include "../queue/preview_queue.h"
#endif

namespace OHOS::VDI::Camera::V1_0 {
namespace {
struct Record {
    const char *id;
    uint8_t facing;
    int32_t angle;
    int32_t bounds[4];
};
#include "report.h"

using panther::Sensors;
panther::CallbackState<sptr<ICameraHostVdiCallback>> callbacks;

Sensors SensorStatus()
{
    unsigned missing = 0;
    for (auto name : {"lwis-sensor-nagual", "lwis-sensor-dokkaebi", "lwis-sensor-sandworm"}) {
        struct stat st {};
        const auto node = std::string("/sys/class/lwis/") + name;
        if (lstat((std::string("/dev/") + name).c_str(), &st) != 0) {
            if (errno != ENOENT || lstat(node.c_str(), &st) == 0 || errno != ENOENT) {
                return Sensors::Unknown;
            }
            ++missing;
            continue;
        }
        if (!S_ISCHR(st.st_mode)) {
            return Sensors::Unknown;
        }
        std::string path = node + "/dev";
        std::unique_ptr<FILE, decltype(&fclose)> file(fopen(path.c_str(), "r"), fclose);
        unsigned majorId, minorId;
        if (!file || fscanf(file.get(), "%u:%u", &majorId, &minorId) != 2 ||
            makedev(majorId, minorId) != st.st_rdev) {
            return Sensors::Unknown;
        }
    }
    if (missing == 3 && access("/dev", R_OK | X_OK) == 0 && access("/sys/class/lwis", R_OK | X_OK) == 0) {
        return Sensors::Absent;
    }
    return missing ? Sensors::Unknown : Sensors::Present;
}

bool CheckSensors()
{
    const auto status = SensorStatus();
    // The HDI host builds its ID map only after GetCameraIds returns.
    // Report only a verified loss of the whole sensor set, outside the lock.
    if (auto cb = callbacks.Observe(status)) {
        for (const auto &record : records) {
            cb->OnCameraStatus(record.id, UN_AVAILABLE);
        }
    }
    return status == Sensors::Present;
}

#ifndef HWL_ENUM_ONLY
using CameraSession = panther::Session<sptr<ICameraDeviceVdiCallback>, sptr<IStreamOperatorVdiCallback>>;
#ifdef HWL_PREVIEW
extern panther::Repeater repeater;
CameraSession session(panther::call, [](uint64_t token) { repeater.Closing(token); });
panther::Repeater repeater;
#else
CameraSession session(panther::call);
#endif

int32_t Status(panther::Result result)
{
    switch (result) {
        case panther::Result::Ok: return NO_ERROR;
        case panther::Result::Invalid: return INVALID_ARGUMENT;
        case panther::Result::Busy: return CAMERA_BUSY;
        case panther::Result::Closed: return CAMERA_CLOSED;
        case panther::Result::Denied: return NO_PERMISSION;
        case panther::Result::Unsupported: return METHOD_NOT_SUPPORTED;
        default: return DEVICE_ERROR;
    }
}

using panther::Preview;
using panther::Result;
static_assert(OHOS_CAMERA_FORMAT_YCBCR_420_888 == 2 && PREVIEW == 0 && ENCODE_TYPE_NULL == 0);
#endif

int32_t BuildAbility(const std::string &id, std::vector<uint8_t> &out)
{
    for (const auto &record : records) {
        if (id != record.id) {
            continue;
        }
        auto data = std::make_shared<OHOS::Camera::CameraMetadata>(9, 256);
        constexpr uint8_t type = OHOS_CAMERA_TYPE_UNSPECIFIED;
        constexpr uint8_t connection = OHOS_CAMERA_CONNECTION_TYPE_BUILTIN;
#if defined(HWL_PREVIEW) || defined(HWL_ENUM_ONLY)
        // CameraKit indexes PhotoSession preview profiles by V1_1::CAPTURE.
        // It also inserts NORMAL and uses NORMAL for our V1_0 CommitStreams.
        constexpr uint8_t mode = 1;
#else
        constexpr uint8_t mode = NORMAL;
#endif
        constexpr uint8_t flash = OHOS_CAMERA_FLASH_FALSE;
#if defined(HWL_PREVIEW) || defined(HWL_ENUM_ONLY)
        // CameraKit removes NV12 for non-system callers. NV21 is produced
        // by the queue's chroma conversion, not a second HAL stream.
        constexpr int32_t formats[] = {OHOS_CAMERA_FORMAT_YCRCB_420_SP, OHOS_CAMERA_FORMAT_YCBCR_420_SP};
        constexpr int32_t streams[] = {formats[0], 640, 480, formats[1], 640, 480};
#else
        constexpr int32_t formats[] = {OHOS_CAMERA_FORMAT_YCBCR_420_888};
        constexpr int32_t streams[] = {formats[0], 640, 480};
#endif
        if (!data->addEntry(OHOS_ABILITY_CAMERA_POSITION, &record.facing, 1) ||
            !data->addEntry(OHOS_ABILITY_CAMERA_TYPE, &type, 1) ||
            !data->addEntry(OHOS_ABILITY_CAMERA_CONNECTION_TYPE, &connection, 1) ||
            !data->addEntry(OHOS_ABILITY_CAMERA_MODES, &mode, 1) ||
            !data->addEntry(OHOS_ABILITY_FLASH_AVAILABLE, &flash, 1) ||
            !data->addEntry(OHOS_SENSOR_ORIENTATION, &record.angle, 1) ||
            !data->addEntry(OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE, record.bounds, 4) ||
            !data->addEntry(OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, streams, std::size(streams)) ||
            !data->addEntry(OHOS_STREAM_AVAILABLE_FORMATS, formats, std::size(formats)) ||
            !OHOS::Camera::MetadataUtils::ConvertMetadataToVec(data, out) || out.empty()) {
            out.clear();
            return DEVICE_ERROR;
        }
        return NO_ERROR;
    }
    return INVALID_ARGUMENT;
}

#ifndef HWL_ENUM_ONLY
// Camera service V1_0 passes the device's static ability back as modeSetting.
// Only the current camera's exact record or the empty diagnostic request is valid.
bool ValidModeSetting(unsigned camera, const std::vector<uint8_t> &settings)
{
    if (settings.empty()) return true;
    std::vector<uint8_t> expected;
    return BuildAbility(std::to_string(camera), expected) == NO_ERROR && expected == settings;
}

#ifdef HWL_PREVIEW
// Match HStreamRepeat::Start's default preview settings. Generate the
// reference locally instead of deserializing untrusted metadata. A request
// for a muted camera must never return live frames.
bool DefaultPreviewSetting(unsigned camera, const std::vector<uint8_t> &settings)
{
    if (settings.empty()) return true;
    std::vector<uint8_t> bytes;
    if (BuildAbility(std::to_string(camera), bytes) != NO_ERROR) return false;
    std::shared_ptr<OHOS::Camera::CameraMetadata> ability;
    OHOS::Camera::MetadataUtils::ConvertVecToMetadata(bytes, ability);
    const uint8_t diagnostic = 1, mute = OHOS_CAMERA_MUTE_MODE_OFF;
    bytes.clear();
    if (!ability || !ability->addEntry(OHOS_CONTROL_VIDEO_DEBUG_SWITCH, &diagnostic, 1) ||
        !OHOS::Camera::MetadataUtils::ConvertMetadataToVec(ability, bytes)) return false;
    // Start(nullptr) and UpdateFrameMuteSettings with no mute tag leave
    // only the DFX switch. WithCapture separately enforces device mute.
    if (bytes == settings) return true;
    bytes.clear();
    return ability->addEntry(OHOS_CONTROL_MUTE_MODE, &mute, 1) &&
        OHOS::Camera::MetadataUtils::ConvertMetadataToVec(ability, bytes) && bytes == settings;
}

using DeviceCallback = sptr<ICameraDeviceVdiCallback>;
using panther::DeviceState;

// HCameraService::UpdateMuteSetting sends a single byte tag in a (1,1)
// metadata container. Compare locally encoded bytes, never decode user input.
bool MatchMute(const std::vector<uint8_t> &settings, uint8_t mode)
{
    auto metadata = std::make_shared<OHOS::Camera::CameraMetadata>(1, 1);
    std::vector<uint8_t> bytes;
    return metadata->addEntry(OHOS_CONTROL_MUTE_MODE, &mode, 1) &&
        OHOS::Camera::MetadataUtils::ConvertMetadataToVec(metadata, bytes) && bytes == settings;
}

bool NotifyTimestamp(uint64_t token, uint64_t shutter)
{
    if (!shutter || shutter > INT64_MAX) return false;
    DeviceCallback cb;
    session.WithDevice(token, [&](DeviceState &device, const DeviceCallback &current) {
        if (device.ShouldNotify(shutter)) cb = current;
        return Result::Ok;
    });
    if (!cb) return true; // Not subscribed, or closed by a preceding callback.
    const int64_t timestamp = static_cast<int64_t>(shutter);
    auto metadata = std::make_shared<OHOS::Camera::CameraMetadata>(1, sizeof(timestamp));
    std::vector<uint8_t> bytes;
    return metadata->addEntry(OHOS_SENSOR_INFO_TIMESTAMP, &timestamp, 1) &&
        OHOS::Camera::MetadataUtils::ConvertMetadataToVec(metadata, bytes) && !bytes.empty() &&
        !cb->OnResult(shutter, bytes);
}
#endif

class Stream final : public IStreamOperatorVdi {
    static bool Supports(const VdiStreamInfo &info)
    {
#ifdef HWL_PREVIEW
        // HStreamCommon maps CameraMetadata formats 3/4 to graphics 25/24.
        // The worker still configures exactly one CP2A Android format 35.
        static_assert(OHOS::GRAPHIC_PIXEL_FMT_YCBCR_420_SP == 24 && OHOS::GRAPHIC_PIXEL_FMT_YCRCB_420_SP == 25);
        static_assert(OHOS::GRAPHIC_CM_SRGB_FULL == Preview::SrgbFull);
        return Preview::Supports(info, true) && (!info.bufferQueue_ || info.bufferQueue_->producer_);
#else
        return Preview::Supports(info);
#endif
    }
public:
    explicit Stream(uint64_t token) : token_(token) {}

    int32_t IsStreamsSupported(VdiOperationMode mode, const std::vector<uint8_t> &settings,
        const std::vector<VdiStreamInfo> &infos, VdiStreamSupportType &type) override
    {
        type = NOT_SUPPORTED;
        return Status(session.WithPreview(token_, [&](Preview &, unsigned camera) {
            if (mode == NORMAL && ValidModeSetting(camera, settings) && infos.size() == 1 && Supports(infos[0])) {
                type = RE_CONFIGURED_REQUIRED;
            }
            return Result::Ok;
        }));
    }

    int32_t CreateStreams(const std::vector<VdiStreamInfo> &infos) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            if (infos.size() != 1 || !Supports(infos[0])) return Result::Invalid;
            const auto &info = infos[0];
            auto result = preview.Create(info.streamId_);
#ifdef HWL_PREVIEW
            if (result == Result::Ok && info.bufferQueue_ && !queue_.Attach(info.bufferQueue_)) {
                preview.Release(info.streamId_);
                return Result::Failed;
            }
            if (result == Result::Ok) {
                format_ = info.format_;
                dataspace_ = info.dataspace_;
                nv21_ = format_ == OHOS::GRAPHIC_PIXEL_FMT_YCRCB_420_SP;
            }
#endif
            return result;
        }));
    }

    int32_t ReleaseStreams(const std::vector<int32_t> &ids) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            if (ids.size() != 1) return Result::Invalid;
#ifdef HWL_PREVIEW
            if (repeater.Active(token_)) return Result::Busy;
#endif
            auto result = preview.Release(ids[0]);
#ifdef HWL_PREVIEW
            if (result == Result::Ok) {
                repeater.Closing(token_);
                queue_.Detach();
            }
#endif
            return result;
        }));
    }

    int32_t CommitStreams(VdiOperationMode mode, const std::vector<uint8_t> &settings) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned camera) {
            if (mode != NORMAL || !ValidModeSetting(camera, settings)) return Result::Invalid;
            return preview.Commit(camera, panther::configurePreview);
        }));
    }

    int32_t GetStreamAttributes(std::vector<VdiStreamAttribute> &out) override
    {
        out.clear();
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            VdiStreamAttribute attr{};
            auto rc = preview.Attributes(attr.streamId_, attr.producerBufferCount_);
            if (rc == Result::Ok) {
                attr.width_ = 640;
                attr.height_ = 480;
                attr.overrideFormat_ = format_;
                attr.overrideDataspace_ = dataspace_;
                out.push_back(attr);
            }
            return rc;
        }));
    }

#ifdef HWL_PREVIEW
#include "capture.inc"
#else
    int32_t AttachBufferQueue(int32_t, const sptr<BufferProducerSequenceable> &) override
    {
        return METHOD_NOT_SUPPORTED;
    }
    int32_t DetachBufferQueue(int32_t) override { return METHOD_NOT_SUPPORTED; }
    int32_t Capture(int32_t, const VdiCaptureInfo &, bool) override { return METHOD_NOT_SUPPORTED; }
    int32_t CancelCapture(int32_t) override { return METHOD_NOT_SUPPORTED; }
#endif
    int32_t ChangeToOfflineStream(const std::vector<int32_t> &, const sptr<IStreamOperatorVdiCallback> &,
        sptr<IOfflineStreamOperatorVdi> &offline) override
    {
        offline = nullptr;
        return METHOD_NOT_SUPPORTED;
    }

private:
    const uint64_t token_;
    int32_t format_ = OHOS_CAMERA_FORMAT_YCBCR_420_888;
    int32_t dataspace_ = 0;
#ifdef HWL_PREVIEW
    bool nv21_ = false;
#endif
};

class Device final : public ICameraDeviceVdi {
public:
    ~Device() override { Close(); }

    int32_t Open(unsigned id, const sptr<ICameraDeviceVdiCallback> &cb)
    {
        return Status(session.Open(id, cb, token_));
    }

    int32_t Close() override { return Status(session.Close(token_)); }

    int32_t GetStreamOperator(const sptr<IStreamOperatorVdiCallback> &cb,
        sptr<IStreamOperatorVdi> &op) override
    {
        if (!cb) return INVALID_ARGUMENT;
        if (op) return CAMERA_BUSY;
        sptr<Stream> stream = new (std::nothrow) Stream(token_);
        if (!stream) return INSUFFICIENT_RESOURCES;
        auto result = session.Bind(token_, cb);
        if (result == Result::Ok) op = stream;
        return Status(result);
    }

#ifdef HWL_PREVIEW
#include "device.inc"
#else
    int32_t UpdateSettings(const std::vector<uint8_t> &) override { return METHOD_NOT_SUPPORTED; }
    int32_t SetResultMode(VdiResultCallbackMode) override { return METHOD_NOT_SUPPORTED; }
    int32_t GetEnabledResults(std::vector<int32_t> &results) override
    {
        results.clear();
        return METHOD_NOT_SUPPORTED;
    }
    int32_t EnableResult(const std::vector<int32_t> &) override { return METHOD_NOT_SUPPORTED; }
    int32_t DisableResult(const std::vector<int32_t> &) override { return METHOD_NOT_SUPPORTED; }
#endif

private:
    uint64_t token_ = 0;
};

#endif // !HWL_ENUM_ONLY

class Host final : public ICameraHostVdi {
public:
    int32_t SetCallback(const sptr<ICameraHostVdiCallback> &cb) override
    {
        if (!cb) {
            return INVALID_ARGUMENT;
        }
        if (SensorStatus() != Sensors::Present) {
            return DEVICE_ERROR;
        }
        return callbacks.Register(cb) ? NO_ERROR : INVALID_ARGUMENT;
    }

    int32_t GetCameraIds(std::vector<std::string> &ids) override
    {
        ids.clear();
        if (CheckSensors()) {
            for (const auto &record : records) {
                ids.emplace_back(record.id);
            }
            callbacks.Enumerated();
        }
        return NO_ERROR;
    }

    int32_t GetCameraAbility(const std::string &id, std::vector<uint8_t> &out) override
    {
        out.clear();
        if (!CheckSensors()) {
            return DEVICE_ERROR;
        }
        return BuildAbility(id, out);
    }

#ifdef HWL_ENUM_ONLY
    // Global enumeration must not interpret an unrelated host fd 198 as
    // a worker socket, even if a client sends a valid OpenCamera request.
    int32_t OpenCamera(const std::string &, const sptr<ICameraDeviceVdiCallback> &,
        sptr<ICameraDeviceVdi> &) override { return METHOD_NOT_SUPPORTED; }
    int32_t CloseAllCameras() override { return NO_ERROR; }
#else
    int32_t OpenCamera(const std::string &id, const sptr<ICameraDeviceVdiCallback> &cb,
        sptr<ICameraDeviceVdi> &device) override
    {
        if (!cb || (id != "0" && id != "1") ||
            std::none_of(std::begin(records), std::end(records), [&](const Record &r) { return id == r.id; })) {
            return INVALID_ARGUMENT;
        }
        if (device != nullptr) {
            return CAMERA_BUSY;
        }
        if (!CheckSensors()) {
            return DEVICE_ERROR;
        }
        // Allocate before the request. Failure cannot leave a worker session behind.
        sptr<Device> candidate = new (std::nothrow) Device();
        if (!candidate) {
            return INSUFFICIENT_RESOURCES;
        }
        const int32_t rc = candidate->Open(id[0] - '0', cb);
        if (rc == NO_ERROR) {
            device = candidate;
        }
        return rc;
    }

    int32_t CloseAllCameras() override { return Status(session.CloseAll()); }
#endif
    int32_t SetFlashlight(const std::string &, bool) override { return METHOD_NOT_SUPPORTED; }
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
        const int32_t rc = host->CloseAllCameras();
#ifdef HWL_PREVIEW
        if (!repeater.Shutdown()) return HDF_FAILURE;
#endif
        callbacks.Reset();
        host->DecStrongRef(base);
        host = nullptr;
        return rc == NO_ERROR ? HDF_SUCCESS : HDF_FAILURE;
    }
    return HDF_SUCCESS;
}
VdiWrapperCameraHost module = {{1, "CameraHostVdiImplement", Create, Destroy}, nullptr};
} // namespace
} // namespace OHOS::VDI::Camera::V1_0

HDF_VDI_INIT(OHOS::VDI::Camera::V1_0::module);
