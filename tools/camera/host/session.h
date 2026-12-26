#pragma once
#include "../bridge/channel.h"
#include <sys/wait.h>
#include <sys/prctl.h>
#include <limits.h>
#include "stream.h"

struct DeviceEvents final : ICameraDeviceVdiCallback {
    int32_t OnError(VdiErrorType, int32_t) override { ++events; return 0; }
    unsigned count = 0;
    uint64_t first = 0;
    int32_t OnResult(uint64_t ns, const std::vector<uint8_t> &bytes) override
    {
        using namespace OHOS::Camera;
        std::shared_ptr<CameraMetadata> data;
        MetadataUtils::ConvertVecToMetadata(bytes, data);
        camera_metadata_item_t item {};
        if (!first || ns != first + count || !data || !data->get() ||
            GetCameraMetadataItemCount(data->get()) != 1 ||
            FindCameraMetadataItem(data->get(), OHOS_SENSOR_INFO_TIMESTAMP, &item) ||
            item.data_type != META_TYPE_INT64 || item.count != 1 || !item.data.i64 ||
            item.data.i64[0] != static_cast<int64_t>(ns)) {
            ++events;
            return -1;
        }
        ++count;
        return 0;
    }
    bool subscribe(ICameraDeviceVdi *device, bool front)
    {
        using namespace OHOS::Camera;
        auto mute = [&](uint8_t mode, int expected) {
            auto data = std::make_shared<CameraMetadata>(1, 1);
            std::vector<uint8_t> bytes;
            return data->addEntry(OHOS_CONTROL_MUTE_MODE, &mode, 1) &&
                MetadataUtils::ConvertMetadataToVec(data, bytes) && device->UpdateSettings(bytes) == expected;
        };
        std::vector<int32_t> tags, want {OHOS_SENSOR_INFO_TIMESTAMP};
        return mute(OHOS_CAMERA_MUTE_MODE_SOLID_COLOR_BLACK, -4) && mute(OHOS_CAMERA_MUTE_MODE_OFF, 0) &&
            !device->GetEnabledResults(tags) && tags.empty() &&
            !device->SetResultMode(front ? Preview::ON_CHANGED : Preview::PER_FRAME) &&
            !device->EnableResult(want) && !device->GetEnabledResults(tags) && tags == want;
    }
};

#include "synthetic.h"

static pid_t startWorker(bool synthetic, unsigned frames)
{
    int pair[2];
    char binary[PATH_MAX];
    if ((!synthetic && !realpath("../hwl", binary)) || socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair) ||
        fcntl(panther::socketFd, F_GETFD) != -1 || errno != EBADF) return -1;
    pid_t parent = getpid();
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent ||
            dup2(pair[1], panther::socketFd) < 0) _exit(101);
        close(pair[0]);
        close(pair[1]);
#ifdef HWL_DRIVER_BINDER
        // The launcher control channel belongs to the HDI host only.
        if (close(STDIN_FILENO) || open("/dev/null", O_RDONLY) != STDIN_FILENO) _exit(101);
#endif
        if (synthetic) _exit(syntheticWorker(frames));
        char env[] = "LD_LIBRARY_PATH=/vendor/panther";
        char *vars[] = {env, nullptr};
        execle("/vendor/panther/linker64", "/vendor/panther/linker64", binary, "--janeiro", nullptr, vars);
        _exit(102);
    }
    if (dup2(pair[0], panther::socketFd) < 0) return -1;
    close(pair[0]);
    close(pair[1]);
    return pid;
}

static int exercise(ICameraHostVdi *host, const std::string &id, bool stream, unsigned frames, bool synthetic, bool repeat)
{
    OHOS::sptr<ICameraDeviceVdi> device, second;
    OHOS::sptr<DeviceEvents> cb = new DeviceEvents();
    if (host->OpenCamera(id, nullptr, second) != -3 || second ||
        host->OpenCamera("unknown", cb, second) != -3 || second) return 40;
    int rc = host->OpenCamera(id, cb, device);
    printf("bridge open=%s rc=%d valid=%d\n", id.c_str(), rc, device != nullptr);
    if (rc || !device) return 41;
    int busy = host->OpenCamera(id, cb, second);
    OHOS::sptr<IStreamOperatorVdi> op;
    if (synthetic && repeat) {
        cb->first = 1000000000ULL + (id == "1" ? frames : 0);
        if (!cb->subscribe(device.GetRefPtr(), id == "1")) return 81;
    }
    if (stream && (rc = preview(host, id, device.GetRefPtr(), op, frames, synthetic, repeat))) return rc;
    if (synthetic && repeat) {
        std::vector<int32_t> tags;
        if (cb->count != frames || device->DisableResult({OHOS_SENSOR_INFO_TIMESTAMP}) ||
            device->GetEnabledResults(tags) || !tags.empty()) return 82;
        printf("timestamp_results=%s count=%u disabled=1\n", id.c_str(), cb->count);
    }
    int closed = device->Close();
    if (stream) {
        std::vector<VdiStreamAttribute> stale;
        if (op->GetStreamAttributes(stale) != Preview::CAMERA_CLOSED) return 58;
    }
    int again = device->Close();
    printf("bridge close=%s rc=%d duplicate=%d again=%d\n", id.c_str(), closed, busy, again);
    return busy == -1 && !second && closed == 0 && again == -5 ? 0 : 42;
}
