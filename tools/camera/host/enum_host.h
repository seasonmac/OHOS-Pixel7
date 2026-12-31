// Restrict each diagnostic host to the matching VDI and worker.
#include <hdf_device_node.h>
#include <iservmgr_hdi.h>
#include "host_init.h"

#if defined(HWL_KIT_CP2A) || defined(HWL_KIT_SYNTH)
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
#ifdef HWL_KIT_STREAM
    if (!lib || !dlsym(lib, "pantherCameraKitStream")) return 50;
#else
    if (lib && dlsym(lib, "pantherCameraKitStream")) return 50;
#endif
#ifdef HWL_KIT_CP2A
    if (!lib || !dlsym(lib, "pantherCameraKitCp2a") || !entry.Init) return 50;
#elif defined(HWL_KIT_SYNTH)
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
                    if (listed() != 1) rc = 54;
#if defined(HWL_KIT_CP2A) || defined(HWL_KIT_SYNTH)
                    // Both one-shot workers exit after the second CLOSE.
                    // Never consume frame packets here. Only the VDI reads them.
                    int status = 0;
                    pid_t done = 0;
#ifdef HWL_KIT_CP2A
                    constexpr int windowMs = 45000;
#else
                    constexpr int windowMs = 10000;
#endif
                    for (int t = 0; !rc && !done && t < windowMs; t += 50) {
                        done = waitpid(kitWorker, &status, WNOHANG);
                        if (done < 0 && errno == EINTR) done = 0;
                        if (!done) usleep(50000);
                    }
                    if (done != kitWorker || !WIFEXITED(status) || WEXITSTATUS(status)) rc = 56;
                    else {
#ifdef HWL_KIT_CP2A
                        puts("cp2a_reaped=1");
#else
                        puts("synthetic_reaped=1");
#endif
                        // Let the final CameraKit close callback return before removal.
                        usleep(500000);
                    }
#else
                    if (!rc) sleep(6);
#endif
                    int removed = node->super.RemoveService(node);
                    printf("remove=%d\n", removed);
#if defined(HWL_KIT_CP2A) || defined(HWL_KIT_SYNTH)
                    if (!done) {
                        shutdown(panther::socketFd, SHUT_RDWR);
                        for (int t = 0; t < 100 && !done; ++t) {
                            done = waitpid(kitWorker, &status, WNOHANG);
                            if (!done) usleep(50000);
                        }
                    }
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
