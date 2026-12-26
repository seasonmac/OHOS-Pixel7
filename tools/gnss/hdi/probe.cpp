// Generated panther HDI v2.0 interface, linked against system libc++.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <iservmgr_hdi.h>
#include <location/gnss/v2_0/ignss_interface.h>
#include "location_vendor_lib.h"
#include <cstdio>
#include <sys/stat.h>
#include <cstring>
#include <dlfcn.h>
#include <unistd.h>
#include <limits.h>
#include <algorithm>

using OHOS::sptr;
using OHOS::HDI::ServiceManager::V1_0::IServiceManager;
using OHOS::HDI::ServiceManager::V1_0::HdiServiceInfo;
namespace GN = OHOS::HDI::Location::Gnss::V2_0;
using GN::IGnssInterface;
using OHOS::HDI::Location::GnssVendorDevice;
using OHOS::HDI::Location::GnssVendorInterface;
static_assert(sizeof(GN::GnssConfigPara) == 16 && sizeof(GnssVendorInterface) == 96);
static_assert(GN::CMD_GNSS_INTERFACE_GET_VERSION == 0);

static bool version(const sptr<IGnssInterface> &api, bool proxy)
{
    if (!api || api->IsProxy() != proxy || api->GetDesc() != IGnssInterface::GetDescriptor()) return false;
    uint32_t major = ~0u, minor = ~0u;
    int rc = api->GetVersion(major, minor);
    printf("instance=%s version_rc=%d major=%u minor=%u\n", proxy ? "remote" : "local", rc, major, minor);
    return !rc && major == 2 && minor == 0;
}

static int remote(bool configure)
{
    // This process has no adapter override.
    constexpr char name[] = "gnss_interface_service";
    auto manager = IServiceManager::Get();
    if (!manager) return 10;
    std::vector<HdiServiceInfo> all;
    std::vector<std::string> services;
    int a = manager->ListAllService(all);
    int b = manager->ListServiceByInterfaceDesc(services, "ohos.hdi.location.gnss.v2_0.IGnssInterface");
    bool listed = std::any_of(all.begin(), all.end(), [](const auto &x) {
        return x.serviceName == "gnss_interface_service";
    });
    bool described = std::find(services.begin(), services.end(), name) != services.end();
    printf("manager=1 list_rc=%d listed=%d descriptor_rc=%d described=%d\n", a, listed, b, described);
    auto api = IGnssInterface::Get(std::string(name), false);
    if (!api) return !a && !listed && !described ? 11 : 12;
    if (!version(api, true)) return 13;
    if (!configure) return 0;
    GN::GnssConfigPara cfg {};
    cfg.gnssBasic.minInterval = 1000;
    cfg.gnssBasic.gnssMode = GN::GNSS_WORKING_MODE_STANDALONE;
    int rc = api->SetGnssConfigPara(cfg);
    printf("remote_config_rc=%d\n", rc);
    return rc ? 14 : 0;
}

#ifdef SESSION_TEST
#include "session.h"
#endif

static int local(bool live = false, bool serve = false, bool candidateService = false)
{
    // Only the temporary process can see the candidate adapter. Verify the
    // loader resolved exactly this table before testing in-memory config.
    char cwd[PATH_MAX], path[PATH_MAX + 32];
    if (!getcwd(cwd, sizeof(cwd))) return 20;
    snprintf(path, sizeof(path), "%s/vendorGnssAdapter.so", cwd);
    auto *candidate = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!candidate) return 20;
    auto *dev = static_cast<const GnssVendorDevice *>(dlsym(candidate, "GnssVendorInterface"));
    if (!dev || dev->size != sizeof(*dev) || !dev->getGnssInterface) return 21;
    auto *expected = dev->getGnssInterface();
    if (!expected || expected->size != sizeof(*expected)) return 22;
    const char *library = candidateService ? "./candidate.so" : "/vendor/lib64/libgnss_interface_service_2.0.z.so";
    void *service = dlopen(library, RTLD_NOW | RTLD_LOCAL);
    if (!service) return 23;
    auto factory = (IGnssInterface *(*)())dlsym(service, "GnssInterfaceImplGetInstance");
    auto loader = (void *(*)())dlsym(service, "_ZN4OHOS3HDI8Location23LocationVendorInterface11GetInstanceEv");
    auto resolve = (const GnssVendorInterface *(*)(const void *))dlsym(service,
        "_ZNK4OHOS3HDI8Location23LocationVendorInterface22GetGnssVendorInterfaceEv");
    if (!factory || !loader || !resolve) return 24;
    Dl_info origin {};
    struct stat requested {}, loaded {};
    if (!dladdr(reinterpret_cast<void *>(factory), &origin) || !origin.dli_fname ||
        stat(library, &requested) || stat(origin.dli_fname, &loaded) ||
        requested.st_dev != loaded.st_dev || requested.st_ino != loaded.st_ino) return 28;
    if (serve) {
        // 0 = installed, 1 = standalone SDK candidate, 2 = packaged service.
        struct stat packaged {};
        const bool bundled = !stat("./libgnss_interface_service_2.0.z.so", &packaged);
        if (bundled && (packaged.st_dev != loaded.st_dev || packaged.st_ino != loaded.st_ino)) return 29;
        printf("service_candidate=%d\n", bundled ? 2 : int(candidateService));
    }
    sptr<IGnssInterface> api = factory();
    if (!version(api, false)) return 25;
    auto *self = loader();
    if (!self || resolve(self) != expected) return 26;
    GN::GnssConfigPara cfg {};
    cfg.gnssBasic.minInterval = 1000;
    cfg.gnssBasic.gnssMode = GN::GNSS_WORKING_MODE_STANDALONE;
#ifdef SESSION_TEST
    if (live) return session(api, cfg, serve);
#else
    (void)live;
    (void)serve;
#endif
    int rc = api->SetGnssConfigPara(cfg);
    printf("adapter_table=96 local_config_rc=%d\n", rc);
    return rc ? 27 : 0;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    setbuf(stdout, nullptr);
#ifdef SESSION_TEST
    if (!strcmp(argv[1], "serve") || !strcmp(argv[1], "candidate")) {
        alarm(85);
        int rc = local(true, true, !strcmp(argv[1], "candidate"));
        printf("server_exit=%d\n", rc);
        return rc;
    }
    bool interval = !strcmp(argv[1], "system-interval");
    bool defaults = !strcmp(argv[1], "system-default");
    bool expiry = !strcmp(argv[1], "system-expiry");
    bool shortSession = !strcmp(argv[1], "system-short");
    if (expiry || shortSession || interval || defaults || !strcmp(argv[1], "system-check") || !strcmp(argv[1], "system-session")) {
        alarm(65);
        if (setgroups(0, nullptr) || setgid(1000) || setuid(1000)) return 46;
        auto api = IGnssInterface::Get(std::string("gnss_interface_service"), false);
        if (!version(api, true)) return 47;
        auto object = OHOS::HDI::hdi_objcast<IGnssInterface>(api);
        if (!object || !object->IsProxyObject()) return 48;
        GN::GnssConfigPara cfg {};
        cfg.gnssBasic.minInterval = interval ? 2000 : 1000;
        cfg.gnssBasic.gnssMode = GN::GNSS_WORKING_MODE_STANDALONE;
        return runClient(object, cfg, !strcmp(argv[1], "system-check"), false, false, defaults,
            expiry ? 15 : shortSession ? 4 : 8);
    }
    if (!strcmp(argv[1], "hold")) {
        alarm(45);
        return binderClient(true, false, true);
    }
    if (!strcmp(argv[1], "binder-check") || !strcmp(argv[1], "binder-session") ||
        !strcmp(argv[1], "binder-death")) {
        alarm(65);
        return binderClient(!strcmp(argv[1], "binder-check"), !strcmp(argv[1], "binder-death"), false);
    }
    if (!strcmp(argv[1], "session")) {
        alarm(65);
        return local(true);
    }
#endif
    alarm(8);
    if (!strcmp(argv[1], "remote")) return remote(false);
    if (!strcmp(argv[1], "remote-config")) return remote(true);
    if (!strcmp(argv[1], "local")) return local();
    return 2;
}
