#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <atomic>
#include <cstdio>
#include <cstring>
#include <grp.h>
#include <sys/prctl.h>
#include <ipc_skeleton.h>
#include <v2_0/fingerprint_auth_interface_proxy.h>
#include <v2_0/all_in_one_executor_proxy.h>
#include "cp3a_geometry.h"
#include "pair_context.h"

namespace fp = OHOS::HDI::FingerprintAuth::V2_0;
using OHOS::IPCSkeleton;
class Watch final : public OHOS::IRemoteObject::DeathRecipient {
public:
    std::atomic<unsigned> count{0};
    void OnRemoteDied(const OHOS::wptr<OHOS::IRemoteObject> &) override { ++count; }
};

int main(int argc, char **argv)
{
    setbuf(stdout, nullptr);
    if (argc != 2 || std::strcmp(argv[1], "client") || !private_binder() ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || setgroups(0, nullptr) ||
        setgid(1000) || setuid(1000) || getuid() != 1000 || getgid() != 1000) return 75;
    char ready;
    if (recv(0, &ready, 1, MSG_TRUNC) != 1 || ready != 'R') return 76;
    auto remote = IPCSkeleton::GetContextObject();
    if (!remote || !remote->IsProxyObject()) return 77;
    uint32_t major = 0, minor = ~0u;
    int rc = fp::FingerprintAuthInterfaceProxy::GetVersion_(major, minor, remote);
    std::printf("fp_client_pid=%d uid=%d version_rc=%d version=%u.%u\n", getpid(), getuid(), rc, major, minor);
    if (rc || major != 2 || minor != 0) return 78;
    std::vector<OHOS::sptr<fp::IAllInOneExecutor>> list;
    rc = fp::FingerprintAuthInterfaceProxy::GetExecutorList_(list, remote);
    std::printf("fp_remote_list_rc=%d count=%zu\n", rc, list.size());
    if (rc || list.size() != 1 || !list[0] || !list[0]->IsProxy()) return 79;
    auto executor = OHOS::HDI::hdi_objcast<fp::IAllInOneExecutor>(list[0]);
    if (!executor || !executor->IsProxyObject()) return 80;
    OHOS::sptr<Watch> watch = new Watch;
    if (!executor->AddDeathRecipient(watch)) return 81;
    // Probe the actual boundary before any OnRegisterFinish. No identity
    // exists for this read-only endpoint. Refuse any successful response.
    fp::ExecutorInfo info{};
    rc = list[0]->GetExecutorInfo(info);
    std::printf("fp_remote_info_rc=%d\n", rc);
    if (!rc || info.sensorId || info.executorMatcher || info.maxTemplateAcl || info.executorRole ||
        info.authType || info.esl || !info.publicKey.empty() || !info.extraInfo.empty()) return 85;
    fp::Property property{};
    rc = list[0]->GetProperty({}, {fp::SENSOR_INFO}, property);
    std::printf("fp_remote_property_rc=%d\n", rc);
    if (rc || property.sensorInfo != CP3A_WIDGET_INFO || watch->count) return 82;
    std::printf("sensorInfo=%s\n", property.sensorInfo.c_str());
    std::vector<OHOS::sptr<fp::IAllInOneExecutor>> again;
    rc = fp::FingerprintAuthInterfaceProxy::GetExecutorList_(again, remote);
    if (rc || again.size() != 1 || !again[0] || !again[0]->IsProxy() ||
        OHOS::HDI::hdi_objcast<fp::IAllInOneExecutor>(again[0]) != executor) return 86;
    fp::Property repeated{};
    rc = again[0]->GetProperty({}, {fp::SENSOR_INFO}, repeated);
    if (rc || property.sensorInfo != repeated.sensorInfo || watch->count) return 87;
    std::puts("fp_repeat_endpoint=1 fp_repeat_property=1");
    if (send(0, "A", 1, MSG_NOSIGNAL) != 1) return 83;
    for (int i = 0; i < 100 && !watch->count; ++i) usleep(50000);
    std::printf("executor_deaths=%u\n", watch->count.load());
    return watch->count == 1 ? 0 : 84;
}
