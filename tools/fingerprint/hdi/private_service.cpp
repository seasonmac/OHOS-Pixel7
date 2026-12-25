// A process-private, one-shot factory. It cannot create an executor unless
// the real HAL was queried before IPC startup, locally or by its parent.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include "property_only.h"
#include "display_property.h"
#ifdef PANTHER_UID_HOST
#include "host_handoff.h"
#include "../display_property_internal.h"
#endif
#include <atomic>
#ifdef PANTHER_PAIR
#include <ipc_skeleton.h>
#include <cstdio>
#endif
#include <fcntl.h>
#include <unistd.h>

#define EXPORT extern "C" __attribute__((visibility("default")))
namespace {
namespace fp = panther::fp;
using OHOS::sptr;
fp::Property snapshot;
pid_t owner;
std::atomic<unsigned> step{0};

#ifdef PANTHER_PAIR
std::atomic<pid_t> clientPid{0};
bool caller(bool list)
{
    int uid = OHOS::IPCSkeleton::GetCallingUid();
    pid_t pid = OHOS::IPCSkeleton::GetCallingPid();
    std::printf("fp_%s_uid=%d fp_%s_pid=%d\n", list ? "list" : "property", uid, list ? "list" : "property", pid);
    if (uid != 1000 || pid <= 1 || pid == getpid()) return false;
    pid_t empty = 0;
    return list ? clientPid.compare_exchange_strong(empty, pid) : clientPid.load() == pid;
}
#endif

bool advance(unsigned current)
{
    return owner == getpid() && step.compare_exchange_strong(current, current + 1);
}

class Sensor final : public panther::PropertyOnly {
public:
    int32_t GetProperty(const panther::Ids &ids, const std::vector<int32_t> &keys, fp::Property &out) override
    {
        out = {};
#ifdef PANTHER_PAIR
        if (!caller(false)) return HDF_FAILURE;
#endif
        if (!ids.empty() || !panther::SensorInfoOnly(keys)) return HDF_ERR_NOT_SUPPORT;
        if (!advance(3)) return HDF_FAILURE;
        out.sensorInfo = snapshot.sensorInfo;
#ifdef PANTHER_PAIR
        std::printf("property_rc=%d stage=%u\n", HDF_SUCCESS, step.load());
#endif
        return HDF_SUCCESS;
    }
};

class PrivateService final : public fp::IFingerprintAuthInterface {
public:
    int32_t GetExecutorList(std::vector<sptr<fp::IAllInOneExecutor>> &out) override
    {
#ifdef PANTHER_PAIR
        if (!caller(true)) return HDF_FAILURE;
#endif
        if (!out.empty() || !advance(2)) return HDF_FAILURE;
        sptr<fp::IAllInOneExecutor> sensor = new (std::nothrow) Sensor();
        if (!sensor) return HDF_FAILURE;
        out.push_back(sensor);
#ifdef PANTHER_PAIR
        std::printf("list_rc=%d stage=%u\n", HDF_SUCCESS, step.load());
#endif
        return HDF_SUCCESS;
    }
};
}

// No parameter allows supplying a synthetic selector or JSON response.
EXPORT int PreparePantherSensor()
{
    if (owner || step.load()) return -1;
    owner = getpid();
#ifdef PANTHER_UID_HOST
    int32_t observed;
    int status = accept_parent_selector(3, &observed);
    close(3);
    panther_sensor_info info{};
    if (status || assign_display_geometry(observed, &info)) return -1;
    snapshot.sensorInfo = info.sensor_info;
    if (!advance(0)) return -1;
#else
    int fd = open(".", O_DIRECTORY | O_CLOEXEC | O_RDONLY);
    if (fd < 0) return -1;
    int32_t observed;
    bool ok = panther::GetSensorInfo(fd, {fp::SENSOR_INFO}, snapshot, observed);
    close(fd);
    if (!ok || snapshot.sensorInfo.empty() || !advance(0)) return -1;
#endif
    return observed;
}

EXPORT fp::IFingerprintAuthInterface *FingerprintAuthInterfaceImplGetInstance()
{
    if (!advance(1)) return nullptr;
    return new (std::nothrow) PrivateService();
}

EXPORT unsigned PantherSensorStage()
{
    return owner == getpid() ? step.load() : 0;
}
