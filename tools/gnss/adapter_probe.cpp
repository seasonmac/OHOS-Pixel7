// Disposable SDK 23 host. Print only lifecycle, aggregate counts and elapsed time.
#include "location_vendor_lib.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <limits.h>
#include <sys/resource.h>
#include <unistd.h>
#include <time.h>
using namespace OHOS::HDI::Location;
#define CLASS "4OHOS3HDI8Location23LocationVendorInterface"
static unsigned reports, peak, fixes, statuses;
static int64_t begin, firstFix = -1, firstSv = -1;
static int64_t ms()
{
    timespec t {};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
static void status(uint16_t *code)
{
    if (!code || !*code || *code > 4) return;
    ++statuses;
    printf("gps_status=%u since_init_ms=%lld\n", (unsigned)*code, (long long)(ms()-begin));
}
static void fix(GnssLocation *p)
{
    if (p && p->size == sizeof(*p) && (p->fieldValidity & 3) == 3 && !fixes++) firstFix = ms()-begin;
}
static void satellites(GnssSatelliteStatus *p)
{
    if (!p || p->size != sizeof(*p) || p->satellitesNum > SATELLITE_NUM_MAXIMUM) return;
    ++reports;
    if (p->satellitesNum && !peak) firstSv = ms()-begin;
    if (p->satellitesNum > peak) peak = p->satellitesNum;
}
static const GnssVendorInterface *load(bool direct)
{
    char cwd[PATH_MAX], name[PATH_MAX + 40];
    if (!getcwd(cwd, sizeof(cwd))) return nullptr;
    snprintf(name, sizeof(name), "%s/vendorGnssAdapter.so", cwd);
    const GnssVendorInterface *resolved = nullptr;
    if (!direct) {
        void *service = dlopen("/vendor/lib64/libgnss_interface_service_2.0.z.so", RTLD_NOW|RTLD_LOCAL);
        if (!service) { printf("service_error=%s\n", dlerror()); return nullptr; }
        auto get = (void *(*)())dlsym(service, "_ZN" CLASS "11GetInstanceEv");
        auto resolve = (const GnssVendorInterface *(*)(const void *))dlsym(service,
            "_ZNK" CLASS "22GetGnssVendorInterfaceEv");
        if (!get || !resolve) { puts("adapter_error=service_symbols"); return nullptr; }
        auto *self = get();
        if (!self) { puts("adapter_error=service_instance"); return nullptr; }
        resolved = resolve(self);
    }
    void *lib = dlopen(name, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { printf("adapter_error=%s\n", dlerror()); return nullptr; }
    auto *dev = static_cast<const GnssVendorDevice *>(dlsym(lib, "GnssVendorInterface"));
    if (!dev || dev->size != sizeof(*dev) || !dev->getGnssInterface) {
        puts("adapter_error=vendor_device");
        return nullptr;
    }
    auto *api = dev->getGnssInterface();
    if (!api || api->size != sizeof(*api)) { puts("adapter_error=vendor_table"); return nullptr; }
    if (!direct) {
        if (resolved != api) {
            puts(resolved ? "adapter_error=service_table_mismatch" : "adapter_error=service_table_null");
            const char *err = dlerror();
            if (err) printf("service_error=%s\n", err);
            return nullptr;
        }
    }
    printf("adapter_loader=%s table_size=%zu\n", direct ? "direct" : "system", api->size);
    return api;
}
int main(int argc, char **argv)
{
    if (argc < 2 || argc > 3 || (argc == 3 && strcmp(argv[2], "direct"))) return 2;
    char *end;
    bool check = argc == 2 && !strcmp(argv[1], "--check-loader");
    long seconds = check ? 0 : strtol(argv[1], &end, 10);
    if (!check && (*end || seconds < 1 || seconds > 60)) return 2;
    setbuf(stdout, nullptr);
    rlimit zero {0,0};
    if (setrlimit(RLIMIT_CORE, &zero)) return 3;
    const auto *api = load(argc == 3);
    if (!api) return 10;
    if (check) return 0;
    GnssCallbackStruct cb {};
    cb.size = sizeof(cb);
    cb.gnssCallback.size = sizeof(cb); // match GetGnssBasicCallbackMethods on panther
    cb.gnssCallback.locationUpdate = fix;
    cb.gnssCallback.satelliteStatusUpdate = satellites;
    cb.gnssCallback.gnssWorkingStatusUpdate = status;
    int init = api->enableGnss(&cb);
    printf("init=%d\n", init);
    if (init) return 13;
    GnssConfigParameter config {};
    config.size = sizeof(config);
    config.startCategory = 1;
    config.u.gnssBasicConfig = {sizeof(GnssBasicConfigPara), 1000, 1};
    int mode = api->setGnssConfigPara(&config);
    printf("mode=%d\n", mode);
    begin = ms();
    int start = mode ? -1 : api->startGnss(1);
    printf("start=%d\n", start);
    if (!start) sleep(seconds);
    int stop = api->stopGnss(1);
    printf("stop=%d\n", stop);
    int disabled = api->disableGnss();
    printf("cleanup=%d elapsed_ms=%lld status=%u sv_reports=%u peak_sv=%u first_sv_ms=%lld "
           "location_reports=%u valid=%d first_fix_ms=%lld\n", !disabled && !stop && !start,
           (long long)(ms()-begin), statuses, reports, peak, (long long)firstSv,
           fixes, fixes > 0, (long long)firstFix);
    return mode ? 14 : start ? 15 : stop || disabled ? 16 : fixes ? 0 : peak ? 18 : 19;
}
