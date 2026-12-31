// A public trial requires a dedicated build and matching action.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <cstdio>
#include <fcntl.h>
#include <grp.h>
#include <sched.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>
#include "v1_0/icamera_host_vdi.h"

#include "metadata_utils.h"
#include "camera_device_ability_items.h"
#include "camera_metadata_operator.h"

static bool validate(const std::string &id, const std::vector<uint8_t> &bytes)
{
    using namespace OHOS::Camera;
    std::shared_ptr<CameraMetadata> data;
    MetadataUtils::ConvertVecToMetadata(bytes, data);
    if (!data || !data->get() || GetCameraMetadataItemCount(data->get()) != 9 ||
        (id != "0" && id != "1")) return false;
    const bool back = id == "0";
    camera_metadata_item_t item {};
    auto ints = [&](uint32_t tag, std::initializer_list<int32_t> expected) {
        return !FindCameraMetadataItem(data->get(), tag, &item) &&
            item.data_type == 1 && item.count == expected.size() && item.data.i32 &&
            std::equal(expected.begin(), expected.end(), item.data.i32);
    };
    auto byte = [&](uint32_t tag, uint8_t value) {
        return !FindCameraMetadataItem(data->get(), tag, &item) &&
            item.data_type == 0 && item.count == 1 && item.data.u8 && item.data.u8[0] == value;
    };
    return byte(OHOS_ABILITY_CAMERA_POSITION, back ? OHOS_CAMERA_POSITION_BACK : OHOS_CAMERA_POSITION_FRONT) &&
        byte(OHOS_ABILITY_CAMERA_TYPE, OHOS_CAMERA_TYPE_UNSPECIFIED) &&
        byte(OHOS_ABILITY_CAMERA_CONNECTION_TYPE, OHOS_CAMERA_CONNECTION_TYPE_BUILTIN) &&
#ifdef HWL_PREVIEW
        byte(OHOS_ABILITY_CAMERA_MODES, 1) &&
#else
        byte(OHOS_ABILITY_CAMERA_MODES, OHOS::VDI::Camera::V1_0::NORMAL) &&
#endif
        byte(OHOS_ABILITY_FLASH_AVAILABLE, OHOS_CAMERA_FLASH_FALSE) &&
        ints(OHOS_SENSOR_ORIENTATION, {back ? 90 : 270}) &&
        ints(OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE, {0, 0, back ? 4080 : 3440, back ? 3072 : 2448}) &&
#ifdef HWL_PREVIEW
        ints(OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS,
             {OHOS_CAMERA_FORMAT_YCRCB_420_SP, 640, 480, OHOS_CAMERA_FORMAT_YCBCR_420_SP, 640, 480}) &&
        ints(OHOS_STREAM_AVAILABLE_FORMATS, {OHOS_CAMERA_FORMAT_YCRCB_420_SP, OHOS_CAMERA_FORMAT_YCBCR_420_SP});
#else
        ints(OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, {OHOS_CAMERA_FORMAT_YCBCR_420_888, 640, 480}) &&
        ints(OHOS_STREAM_AVAILABLE_FORMATS, {OHOS_CAMERA_FORMAT_YCBCR_420_888});
#endif
}

using namespace OHOS::VDI::Camera::V1_0;
static unsigned destroyed, events;
struct Callback final : ICameraHostVdiCallback {
    ~Callback() override { ++destroyed; }
    int32_t OnCameraStatus(const std::string &, VdiCameraStatus) override { ++events; return 0; }
    int32_t OnFlashlightStatus(const std::string &, VdiFlashlightStatus) override { ++events; return 0; }
    int32_t OnCameraEvent(const std::string &, VdiCameraEvent) override { ++events; return 0; }
    const OHOS::sptr<OHOS::IRemoteObject> Remote() const override { return nullptr; }
};
constexpr char name[] = "libpanther_camera_vdi.z.so";
constexpr char path[] = "/vendor/lib64/libpanther_camera_vdi.z.so";

static int isolate()
{
    if (unshare(CLONE_NEWNS) || mount(nullptr, "/", nullptr, MS_REC | MS_PRIVATE, nullptr)) return 1;
    // Keep the stock Surface mapper visible across the private VDI mount.
    constexpr char passthrough[] = "/vendor/lib64/passthrough";
    int original = open(passthrough, O_DIRECTORY | O_RDONLY | O_CLOEXEC);
    if (original < 0) return 15;
    if (mount("tmpfs", "/vendor/lib64", "tmpfs", MS_NOSUID | MS_NODEV, "mode=0755,size=1m")) return 2;
    char source[64];
    snprintf(source, sizeof(source), "/proc/self/fd/%d", original);
    if (mkdir(passthrough, 0755) || mount(source, passthrough, nullptr, MS_BIND, nullptr) ||
        mount(nullptr, passthrough, nullptr, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | MS_NODEV, nullptr) ||
        close(original)) return 16;
    int fd = open(path, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0 || close(fd) || mount(name, path, nullptr, MS_BIND, nullptr) ||
        mount(nullptr, path, nullptr, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | MS_NODEV, nullptr)) return 3;
    if (chdir("/") || setgroups(0, nullptr) || setgid(3028) || setuid(3028) || geteuid() != 3028) return 4;
    return 0;
}

#include "driver.h"
#include "session.h"

int main(int argc, char **argv)
{
    setbuf(stdout, nullptr);
    alarm(12);
#ifdef HWL_ENUM_HOST
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "absent")) return listed() == 0 ? 0 : 3;
#ifdef HWL_KIT_CP2A
    if (strcmp(argv[1], "kit-cp2a")) return 2;
    alarm(125);
    publishEnum = true;
    kitWorker = startWorker(false, panther::previewLimit);
    if (kitWorker < 0 || !panther::waitReady(true, 30000)) return 112;
    puts("kit_ready=cp2a");
#elif defined(HWL_KIT_SYNTH)
#ifdef HWL_KIT_STREAM
    if (strcmp(argv[1], "kit-stream")) return 2;
#elif defined(HWL_KIT_DISPLAY)
    if (strcmp(argv[1], "kit-display")) return 2;
#else
    if (strcmp(argv[1], "kit-trial")) return 2;
#endif
    alarm(16);
    publishEnum = true;
    kitWorker = startWorker(true, panther::previewLimit);
    if (kitWorker < 0 || !panther::waitReady(false, 3000)) return 112;
    puts("kit_ready=synthetic");
#else
    publishEnum = !strcmp(argv[1], "enum-trial");
#endif
    if (!publishEnum && strcmp(argv[1], "enum-check")) return 2;
    return driverProbe();
#endif
    if (argc == 2 && !strcmp(argv[1], "driver")) return driverProbe();
#ifdef HWL_DRIVER_BINDER
    const bool realDriver = argc == 2 && !strcmp(argv[1], "binder-cp2a-host");
    const bool realClient = argc == 2 && !strcmp(argv[1], "binder-cp2a-client");
    if (realClient) alarm(128);
    if (realClient || (argc == 2 && !strcmp(argv[1], "binder-client"))) return cameraClient(realClient);
    privateServer = realDriver || (argc == 2 && !strcmp(argv[1], "binder-host"));
    if (privateServer && (!privateContext() || !Alloc::allocatorLibrary())) return 120;
    if (!privateServer) return 2;
    const bool driverRepeat = true;
#else
    const bool realDriver = argc == 2 && (!strcmp(argv[1], "driver-cp2a") || !strcmp(argv[1], "driver-cp2a-repeat"));
    const bool driverRepeat = argc == 2 && (!strcmp(argv[1], "driver-repeat") || !strcmp(argv[1], "driver-cp2a-repeat"));
#endif
    const bool driverCapture = driverRepeat || (argc == 2 && !strcmp(argv[1], "driver-capture"));
    if (driverCapture || realDriver || (argc == 2 && !strcmp(argv[1], "driver-config"))) {
#ifndef HWL_PREVIEW
        if (driverCapture || realDriver) return 113;
#endif
        if (realDriver) alarm(driverRepeat ? 125 : 50);
        puts(realDriver ? "driver_source=cp2a" : "driver_source=synthetic");
        unsigned count = driverRepeat ? panther::previewLimit : (driverCapture || realDriver) ? 1 : 0;
        pid_t worker = startWorker(!realDriver, count);
        if (worker < 0) return 112;
        int rc = driverProbe(true, count, realDriver);
        close(panther::socketFd);
        int status = 0;
        bool done = waitpid(worker, &status, 0) == worker && WIFEXITED(status) && WEXITSTATUS(status) == 0;
        printf("driver_config_rc=%d worker_ok=%d\n", rc, done);
        return rc ? rc : (done ? 0 : 113);
    }
    bool repeat = argc == 2 && (!strcmp(argv[1], "repeat") || !strcmp(argv[1], "synthetic-repeat"));
    bool burst = repeat || (argc == 2 && (!strcmp(argv[1], "burst") || !strcmp(argv[1], "synthetic-burst")));
    bool synthetic = argc == 2 && (!strcmp(argv[1], "synthetic-repeat") || !strcmp(argv[1], "synthetic") || !strcmp(argv[1], "synthetic-burst"));
    if (synthetic) puts("source=synthetic");
    unsigned frames = burst ? panther::previewLimit :
        (synthetic || (argc == 2 && !strcmp(argv[1], "preview")) ? 1u : 0u);
    bool stream = frames || (argc == 2 && !strcmp(argv[1], "stream"));
    bool bridge = stream || (argc == 2 && !strcmp(argv[1], "session"));
    if (bridge) alarm(burst && !synthetic ? 125 : 50);
    pid_t worker = bridge ? startWorker(synthetic, frames) : 0;
    if (worker < 0) return 35;
    int rc = isolate();
    if (rc) { perror("isolate"); return rc; }
    auto *obj = HdfLoadVdi(name);
    if (!obj) { puts("load failed"); return 5; }
    if (HdfGetVdiVersion(obj) != 1 || !obj->vdiBase) return 6;
    auto *host = reinterpret_cast<VdiWrapperCameraHost *>(obj->vdiBase)->module;
    if (!host || host->SetCallback(nullptr) != OHOS::VDI::Camera::V1_0::INVALID_ARGUMENT) return 11;
    if (host->SetCallback(new Callback) || destroyed) return 12;
    if (host->SetCallback(new Callback) || destroyed != 1) return 13;
    std::vector<std::string> ids;
    if (!host || host->GetCameraIds(ids) || ids.size() != 2 || ids[0] == ids[1]) return 7;
    for (auto &id : ids) {
        std::vector<uint8_t> ability, second;
        if (id.empty() || host->GetCameraAbility(id, ability) || ability.empty() ||
            host->GetCameraAbility(id, second) || ability != second) return 8;
        if (!validate(id, ability)) return 10;
        if (bridge && (rc = exercise(host, id, stream, frames, synthetic, repeat))) {
            printf("exercise failed rc=%d\n", rc);
            return rc;
        }
        printf("id=%s tags=9 ability_bytes=%zu\n", id.c_str(), ability.size());
    }
    std::vector<uint8_t> invalid;
    if (!host->GetCameraAbility("unknown", invalid)) return 9;
    if (bridge) {
        close(panther::socketFd);
        int status = 0;
        if (waitpid(worker, &status, 0) != worker || !WIFEXITED(status) || WEXITSTATUS(status)) return 43;
        puts("bridge worker_reaped=1");
    }
    HdfCloseVdi(obj);
    if (destroyed != 2 || events) return 14;
    puts("callbacks=replaced released=2 unsolicited=0");
    puts("VDI_OK version=1 cameras=2 closed=1");
    return 0;
}
