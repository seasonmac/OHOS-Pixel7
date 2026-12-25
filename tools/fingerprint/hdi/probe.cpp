// Link the real Panther system HDI and libc++ (__h), not the SDK's __n1.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <iservmgr_hdi.h>
#include <fingerprint_auth/v2_0/ifingerprint_auth_interface.h>
#include "display_property.h"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>

namespace {
using OHOS::sptr;
namespace fp = OHOS::HDI::FingerprintAuth::V2_0;
using OHOS::HDI::ServiceManager::V1_0::IServiceManager;
using OHOS::HDI::ServiceManager::V1_0::HdiServiceInfo;
using Bytes = std::vector<uint8_t>;
using Ids = std::vector<uint64_t>;
using Callback = sptr<fp::IExecutorCallback>;

static_assert(fp::CMD_ALL_IN_ONE_EXECUTOR_GET_PROPERTY == 10 && fp::SENSOR_INFO == 5);

// Not registered with HDF or returned from a service factory. In particular,
// there is no executor identity, credential operation or successful callback.
class SensorProperties final : public fp::IAllInOneExecutor {
public:
    explicit SensorProperties(int directory) : directory_(directory) {}

    int32_t GetProperty(const Ids &ids, const std::vector<int32_t> &keys, fp::Property &out) override
    {
        out = {};
        if (!ids.empty() || !panther::SensorInfoOnly(keys)) return HDF_ERR_NOT_SUPPORT;
        int32_t observed;
        return panther::GetSensorInfo(directory_, keys, out, observed) ? HDF_SUCCESS : HDF_FAILURE;
    }
    int32_t GetExecutorInfo(fp::ExecutorInfo &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t OnRegisterFinish(const Ids &, const Bytes &, const Bytes &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t Cancel(uint64_t) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t SendMessage(uint64_t, int32_t, const Bytes &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t Enroll(uint64_t, const Bytes &, const Callback &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t Authenticate(uint64_t, const Ids &, bool, const Bytes &, const Callback &) override
    {
        return HDF_ERR_NOT_SUPPORT;
    }
    int32_t Identify(uint64_t, const Bytes &, const Callback &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t Delete(const Ids &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t SendCommand(int32_t, const Bytes &, const Callback &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t SetCachedTemplates(const Ids &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t RegisterSaCommandCallback(const sptr<fp::ISaCommandCallback> &) override
    {
        return HDF_ERR_NOT_SUPPORT;
    }
private:
    const int directory_;
};

template <typename T>
bool version(T &object, bool remote)
{
    uint32_t major = 0, minor = ~0u;
    if (object.IsProxy() != remote || object.GetDesc() != T::GetDescriptor()) return false;
    int rc = object.GetVersion(major, minor);
    std::printf("remote=%d version_rc=%d version=%u.%u\n", remote, rc, major, minor);
    return rc == HDF_SUCCESS && major == 2 && minor == 0;
}

int discover()
{
    constexpr char name[] = "fingerprint_auth_interface_service";
    auto manager = IServiceManager::Get();
    if (!manager) return 10;
    std::vector<HdiServiceInfo> all;
    std::vector<std::string> names;
    int a = manager->ListAllService(all);
    int b = manager->ListServiceByInterfaceDesc(names, "ohos.hdi.fingerprint_auth.v2_0.IFingerprintAuthInterface");
    bool listed = std::any_of(all.begin(), all.end(), [](const auto &entry) {
        return entry.serviceName == "fingerprint_auth_interface_service";
    });
    bool described = std::find(names.begin(), names.end(), name) != names.end();
    std::printf("list_rc=%d listed=%d descriptor_rc=%d described=%d\n", a, listed, b, described);
    if (a || b) return 11;
    if (!listed || !described) return 12; // Never attempt to start an absent service.
    auto service = fp::IFingerprintAuthInterface::Get(std::string(name), false);
    if (!service || !version(*service, true)) return 13;
    std::puts("FP_HDI_DISCOVERED");
    return 0;
}

__attribute__((noinline)) int read_property(fp::IAllInOneExecutor &executor)
{
    if (!version(executor, false)) return 20;
    fp::Property value{};
    if (executor.GetProperty({}, {}, value) != HDF_ERR_NOT_SUPPORT ||
        !value.sensorInfo.empty()) return 21;
    int rc = executor.GetProperty({}, {fp::SENSOR_INFO}, value);
    std::printf("local_property_rc=%d\n", rc);
    if (rc != HDF_SUCCESS || value.sensorInfo.empty()) return 22;
    std::printf("sensorInfo=%s\n", value.sensorInfo.c_str());
    std::puts("FP_HDI_LOCAL_PROPERTY_OK");
    return 0;
}

int local()
{
    int dir = open(".", O_RDONLY | O_CLOEXEC | O_DIRECTORY);
    if (dir < 0) return 23;
    int result;
    {
        SensorProperties properties(dir);
        result = read_property(properties);
    }
    close(dir);
    return result;
}
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (!std::strcmp(argv[1], "discover")) return discover();
    if (!std::strcmp(argv[1], "local")) return local();
    return 2;
}
