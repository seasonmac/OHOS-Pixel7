// Inspect only HDI descriptors and versions of already published services.
// The v4.1 UserAuth proxy delegates GetVersion_ to v4.0.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <iservmgr_hdi.h>
#include <pin_auth/v3_0/pin_auth_interface_proxy.h>
#include <user_auth/v4_0/user_auth_interface_proxy.h>
#include <v2_0/fingerprint_auth_interface_proxy.h>
#include <algorithm>
#include "lookup.h"
#include <cstdio>
#include <cstring>

namespace {
using namespace OHOS::HDI;
using namespace ServiceManager::V1_0;
using Version = decltype(&PinAuth::V3_0::PinAuthInterfaceProxy::GetVersion_);
struct Endpoint {
    const char *name;
    const char *descriptor;
    Version query;
    uint32_t major, minor;
};

int inspect(IServiceManager &manager, const std::vector<HdiServiceInfo> &all, const Endpoint &e)
{
    std::vector<std::string> names;
    auto listed = std::count_if(all.begin(), all.end(), [&](const auto &item) { return item.serviceName == e.name; });
    auto rc = manager.ListServiceByInterfaceDesc(names, e.descriptor);
    auto described = std::count(names.begin(), names.end(), e.name);
    std::printf("%s listed=%ld desc_rc=%d matched=%ld total=%zu\n",
        e.name, long(listed), rc, long(described), names.size());
    auto status = panther::classify(listed, described, names.size());
    if (rc || status == panther::Lookup::Inconsistent) return 1;
    if (status == panther::Lookup::Absent) return 2;
    auto object = manager.GetService(e.name);
    if (!object || !object->IsProxyObject()) return 3;
    uint32_t major = 0, minor = ~0u;
    rc = e.query(major, minor, object);
    std::printf("%s remote=%d rc=%d version=%u.%u\n", e.name, object->IsProxyObject(), rc, major, minor);
    return !rc && major == e.major && minor == e.minor ? 0 : 4;
}
}

int main(int argc, char **argv)
{
    if (argc != 2 || std::strcmp(argv[1], "versions")) return 2;
    auto manager = IServiceManager::Get();
    std::vector<HdiServiceInfo> all;
    if (!manager || manager->ListAllService(all)) return 10;
    int user = inspect(*manager, all, {"user_auth_interface_service", "ohos.hdi.user_auth.v4_1.IUserAuthInterface",
        UserAuth::V4_0::UserAuthInterfaceProxy::GetVersion_, 4, 1});
    int pin = inspect(*manager, all, {"pin_auth_interface_service", "ohos.hdi.pin_auth.v3_0.IPinAuthInterface",
        PinAuth::V3_0::PinAuthInterfaceProxy::GetVersion_, 3, 0});
    int fp = inspect(*manager, all, {"fingerprint_auth_interface_service",
        "ohos.hdi.fingerprint_auth.v2_0.IFingerprintAuthInterface",
        FingerprintAuth::V2_0::FingerprintAuthInterfaceProxy::GetVersion_, 2, 0});
    std::printf("user_probe=%d pin_probe=%d fp_probe=%d\n", user, pin, fp);
    if (user || pin || (fp && fp != 2)) return 11;
    std::puts(fp == 2 ? "FP_HDI_ABSENT" : "FP_HDI_VERSION_OK");
    return 0;
}
