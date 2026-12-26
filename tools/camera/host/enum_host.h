// Only the dedicated CameraKit test build has a worker, always synthetic.
#include <hdf_device_node.h>
#include <iservmgr_hdi.h>
#include "host_init.h"

#ifdef HWL_KIT_SYNTH
#include <sys/wait.h>
static pid_t kitWorker;
#endif
static bool publishEnum;
static int listed()
{
    using namespace OHOS::HDI::ServiceManager::V1_0;
    auto mgr = IServiceManager::Get();
    std::vector<HdiServiceInfo> all;
    if (!mgr || mgr->ListAllService(all) || all.empty()) return -1;
    int count = 0;
    for (const auto &item : all) if (item.serviceName == "camera_service") ++count;
    printf("hdf_camera=%d total=%zu\n", count, all.size());
    return count;
}

static int enumHost(HdfDriverEntry &entry)
{
    auto *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
#ifdef HWL_KIT_SYNTH
    if (!lib || !dlsym(lib, "pantherCameraKitSynthetic") || !entry.Init) return 50;
#else
    if (!lib || !dlsym(lib, "pantherCameraEnumerationOnly") || !entry.Init) return 50;
#endif
    HdfDeviceInfo info {};
    info.deviceId = MK_DEVID(11, 0, 0);
    info.policy = SERVICE_POLICY_CAPACITY;
    info.permission = 0664;
    info.moduleName = "libcamera_host_service_1.0.z.so";
    info.deviceName = "camera_device";
    info.deviceMatchAttr = "";
    info.svcName = "camera_service";
    auto *node = HdfDeviceNodeNewInstance(&info, nullptr);
    if (!node) return 51;
    auto &device = node->deviceObject;
    int rc = entry.Bind(&device);
    printf("bind=%d\n", rc);
    if (!rc) {
        rc = entry.Init(&device);
        printf("init=%d\n", rc);
        if (!rc && (!device.service || !device.service->Dispatch || !initializeHost(device))) rc = 52;
        if (!rc) rc = enumerate(device, false, 0, false);
        if (!rc && publishEnum) {
            if (!node->super.PublishService || !node->super.RemoveService || listed() != 0) rc = 53;
            else {
                rc = node->super.PublishService(node);
                printf("publish=%d\n", rc);
                if (!rc) {
                    // Keep all dispatch targets alive until process exit.
#ifdef HWL_KIT_SYNTH
                    if (listed() == 1) sleep(10);
#else
                    if (listed() == 1) sleep(6);
#endif
                    else rc = 54;
                    int removed = node->super.RemoveService(node);
                    printf("remove=%d\n", removed);
#ifdef HWL_KIT_SYNTH
                    int status = 0;
                    if (waitpid(kitWorker, &status, WNOHANG) != kitWorker || !WIFEXITED(status) ||
                        WEXITSTATUS(status)) rc = 56;
                    else puts("synthetic_reaped=1");
#endif
                    _exit(removed || listed() != 0 ? 55 : rc);
                }
            }
        }
        entry.Release(&device);
    }
    HdfDeviceNodeFreeInstance(node);
    printf("enum_released=1 rc=%d\n", rc);
    return rc;
}
