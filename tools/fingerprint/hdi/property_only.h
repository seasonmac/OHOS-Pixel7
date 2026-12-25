#pragma once
#include <fingerprint_auth/v2_0/ifingerprint_auth_interface.h>

namespace panther {
using OHOS::sptr;
namespace fp = OHOS::HDI::FingerprintAuth::V2_0;
using Bytes = std::vector<uint8_t>;
using Ids = std::vector<uint64_t>;
using Callback = sptr<fp::IExecutorCallback>;

static_assert(fp::CMD_ALL_IN_ONE_EXECUTOR_GET_PROPERTY == 10 && fp::SENSOR_INFO == 5);

// The property operation is intentionally abstract. No identity or credential path.
class PropertyOnly : public fp::IAllInOneExecutor {
public:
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
};
}
