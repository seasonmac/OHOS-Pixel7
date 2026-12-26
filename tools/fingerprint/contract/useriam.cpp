// Compile with -fsyntax-only. No method is called, no object instantiated.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <type_traits>
#include <fingerprint_auth/v2_0/ifingerprint_auth_interface.h>
#include <user_auth/v4_1/iuser_auth_interface.h>

namespace fp = OHOS::HDI::FingerprintAuth::V2_0;
namespace iam = OHOS::HDI::UserAuth::V4_0;
namespace ext = OHOS::HDI::UserAuth::V4_1;
using Bytes = std::vector<uint8_t>;
using Ids = std::vector<uint64_t>;
using Executor = fp::IAllInOneExecutor;
using Callback = OHOS::sptr<fp::IExecutorCallback>;
using Auth = ext::IUserAuthInterface;
using Base = iam::IUserAuthInterface;

template<class T, class... Args> using Method = int32_t (T::*)(Args...);
static_assert(std::is_base_of_v<Base, Auth>);
static_assert(std::is_same_v<decltype(&fp::IFingerprintAuthInterface::GetExecutorList),
    Method<fp::IFingerprintAuthInterface, std::vector<OHOS::sptr<Executor>>&>>);
static_assert(std::is_same_v<decltype(&Executor::GetExecutorInfo), Method<Executor, fp::ExecutorInfo&>>);
static_assert(std::is_same_v<decltype(fp::ExecutorInfo::sensorId), uint16_t>);
static_assert(std::is_same_v<decltype(iam::ExecutorRegisterInfo::executorSensorHint), uint32_t>);
static_assert(std::is_same_v<decltype(fp::ExecutorInfo::publicKey), Bytes>);
static_assert(std::is_same_v<decltype(iam::ExecutorRegisterInfo::publicKey), Bytes>);
static_assert(std::is_same_v<decltype(&Auth::AddExecutor),
    Method<Base, const iam::ExecutorRegisterInfo&, uint64_t&, Bytes&, Ids&>>);
static_assert(std::is_same_v<decltype(&Executor::OnRegisterFinish),
    Method<Executor, const Ids&, const Bytes&, const Bytes&>>);
static_assert(std::is_same_v<decltype(&Auth::BeginEnrollmentExt),
    Method<Auth, const Bytes&, const ext::EnrollParamExt&, iam::ScheduleInfo&>>);
static_assert(std::is_same_v<decltype(&Auth::BeginAuthenticationExt),
    Method<Auth, uint64_t, const ext::AuthParamExt&, std::vector<iam::ScheduleInfo>&>>);
static_assert(std::is_same_v<decltype(&Executor::Enroll),
    Method<Executor, uint64_t, const Bytes&, const Callback&>>);
static_assert(std::is_same_v<decltype(&Executor::Authenticate),
    Method<Executor, uint64_t, const Ids&, bool, const Bytes&, const Callback&>>);
static_assert(std::is_same_v<decltype(&fp::IExecutorCallback::OnResult),
    Method<fp::IExecutorCallback, int32_t, const Bytes&>>);
static_assert(std::is_same_v<decltype(&Auth::UpdateEnrollmentResult),
    Method<Base, int32_t, const Bytes&, iam::EnrollResultInfo&>>);
static_assert(std::is_same_v<decltype(&Auth::UpdateAuthenticationResult),
    Method<Base, uint64_t, const Bytes&, iam::AuthResultInfo&, iam::EnrolledState&>>);
static_assert(std::is_same_v<decltype(&Auth::GetSignedExecutorInfo),
    Method<Base, const std::vector<int32_t>&, int32_t, const std::string&, Bytes&>>);
