// Public device/service discovery only. Never load the SA, enable, configure
// or start a receiver. UNIX credentials do not reproduce a native SA token.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <idevmgr_hdi.h>
#include <iservmgr_hdi.h>
#include <location/gnss/v2_0/ignss_interface.h>
#include <parameters.h>
#include <grp.h>
#include <unistd.h>
#include <cstdio>

using namespace OHOS::HDI::DeviceManager::V1_0;
using namespace OHOS::HDI::ServiceManager::V1_0;
using OHOS::HDI::Location::Gnss::V2_0::IGnssInterface;

int main(int argc, char **)
{
    // Match locationsa.cfg and /system/etc/group before the first lookup.
    const gid_t groups[] = {2000, 1097};
    if (argc != 1 || geteuid() != 0 || setgroups(2, groups) ||
        setgid(1021) || setuid(1021) || geteuid() != 1021 || getegid() != 1021) return 10;
    alarm(10);
    setvbuf(stdout, nullptr, _IONBF, 0);
    const bool panther = OHOS::system::GetParameter("ohos.boot.hardware", "") == "panther";
    const bool supported = OHOS::system::GetBoolParameter("const.location.gps.support", true);
    printf("uid=1021 panther=%d gps_supported=%d\n", panther, supported);
    auto manager = IDeviceManager::Get();
    std::vector<HdiDevHostInfo> hosts;
    int rc = manager ? manager->ListAllDevice(hosts) : -1;
    bool found = false, gnss = false, agnss = false, fence = false;
    for (const auto &host : hosts) {
        if (host.hostName != "location_host") continue;
        found = true;
        for (const auto &dev : host.devInfo) {
            gnss |= dev.servName == "gnss_interface_service";
            agnss |= dev.servName == "agnss_interface_service";
            fence |= dev.servName == "geofence_interface_service";
        }
    }
    printf("device_list_rc=%d location_host=%d gnss=%d agnss=%d geofence=%d\n", rc, found, gnss, agnss, fence);
    auto services = IServiceManager::Get();
    std::vector<HdiServiceInfo> all;
    int listed = services ? services->ListAllService(all) : -1;
    bool published = false;
    for (const auto &svc : all) published |= svc.serviceName == "gnss_interface_service";
    printf("service_list_rc=%d published=%d\n", listed, published);
    // Do not ask the service manager to resolve a missing service.
    if (listed || !published) return 11;
    auto api = IGnssInterface::Get();
    uint32_t major = 0, minor = 0;
    int version = api && api->IsProxy() ? api->GetVersion(major, minor) : -1;
    printf("default_version_rc=%d major=%u minor=%u\n", version, major, minor);
    if (version || major != 2 || minor != 0) return 12;
    if (rc || !gnss) return 13;
    return panther && supported ? 0 : 14;
}
