#include <cstdio>
#include <cstdint>
#include <mutex>
#include <pthread.h>
#include <signal.h>

#include "accesstoken_kit.h"
#include "ipc_object_stub.h"
#include "ipc_skeleton.h"
#include "iservice_registry.h"
#include "gate.h"

extern int Sa30Dispatch(uint32_t code, OHOS::MessageParcel &data, OHOS::MessageParcel &reply);
extern void Sa30Shutdown() __attribute__((weak));

namespace {
using namespace OHOS;
class Service final : public IPCObjectStub {
public:
    Service() : IPCObjectStub(sa30::DESCRIPTOR) {}

    int OnRemoteRequest(uint32_t code, MessageParcel &data, MessageParcel &reply, MessageOption &) override
    {
        if (!sa30::Allowed(IPCSkeleton::IsLocalCalling(), IPCSkeleton::GetCallingUid(),
                           [&data]() { return data.ReadInterfaceToken(); })) {
            return ERR_PERMISSION_DENIED;
        }
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_) return ERR_INVALID_STATE;
        return Sa30Dispatch(code, data, reply);
    }

    void Activate(bool active)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        active_ = active;
    }

private:
    std::mutex mutex_;
    bool active_ = false;
};
}

int main()
{
    using namespace OHOS;
    using namespace OHOS::Security::AccessToken;
    sigset_t signals;
    sigemptyset(&signals);
    sigaddset(&signals, SIGINT);
    sigaddset(&signals, SIGTERM);
    if (pthread_sigmask(SIG_BLOCK, &signals, nullptr) != 0) return 1;
    auto token = static_cast<AccessTokenID>(IPCSkeleton::GetSelfTokenID());
    bool native = AccessTokenKit::GetTokenTypeFlag(token) == ATokenTypeEnum::TOKEN_NATIVE;
    if (!native) {
        std::fprintf(stderr, "SA30 registration denied: native service token required\n");
        return 2;
    }
    auto manager = SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (!manager) return 3;
    sptr<Service> server = new Service;
    sptr<IRemoteObject> object = server;
    if (!sa30::Register(*manager, object, native)) {
        std::fprintf(stderr, "SA30 registration failed or ID occupied\n");
        return 4;
    }
    server->Activate(true);
    std::fprintf(stderr, "SA30 registered id=%d\n", sa30::ID);
    int signo = 0;
    int rc = sigwait(&signals, &signo);
    // Serialize with in-flight requests before releasing process-owned resources.
    server->Activate(false);
    bool removed = sa30::Unregister(*manager, object);
    if (Sa30Shutdown) Sa30Shutdown();
    std::fprintf(stderr, "SA30 stopped removed=%d signal=%d\n", removed, signo);
    return rc == 0 && removed ? 0 : 5;
}
