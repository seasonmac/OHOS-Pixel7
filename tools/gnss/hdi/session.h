#pragma once
#include <atomic>
#include <grp.h>
#include <time.h>

static long long monotonicMs()
{
    timespec t {};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}
#include <object_collector.h>
#include <v2_0/gnss_interface_proxy.h>

// Count callbacks only. Do not print coordinates, NMEA or satellite IDs.
struct SessionCallbacks final : GN::IGnssCallback {
    std::atomic<unsigned> statuses{0}, reports{0}, fixes{0}, peak{0};
    int32_t ReportLocation(const GN::LocationInfo &) override { ++fixes; return 0; }
    int32_t ReportGnssWorkingStatus(GN::GnssWorkingStatus s) override
    {
        if (s < 1 || s > 4) return -1;
        statuses |= 1u << s;
        printf("working_status=%d\n", int(s));
        return 0;
    }
    int32_t ReportSatelliteStatusInfo(const GN::SatelliteStatusInfo &info) override
    {
        unsigned n = peak.load();
        while (n < info.satellitesNumber && !peak.compare_exchange_weak(n, info.satellitesNumber)) {}
        ++reports;
        return 0;
    }
    int32_t ReportNmea(int64_t, const std::string &, int32_t) override { return 0; }
    int32_t ReportGnssCapabilities(uint32_t) override { return 0; }
    int32_t RequestGnssReferenceInfo(GN::GnssRefInfoType) override { return -1; }
    int32_t RequestPredictGnssData() override { return -1; }
    int32_t ReportCachedLocation(const std::vector<GN::LocationInfo> &) override { return -1; }
    int32_t ReportGnssNiNotification(const GN::GnssNiNotificationRequest &) override { return -1; }
};

static int session(const sptr<IGnssInterface> &api, const GN::GnssConfigPara &cfg)
{
    if (setgroups(0, nullptr) || setgid(1022) || setuid(1022) || geteuid() != 1022) return 30;
    // EnableGnss expects the generated callback proxy. Round-trip through
    // both original parcel codecs, even with the implementation local.
    if (!dlopen("/vendor/lib64/liblocation_gnss_stub_2.0.z.so", RTLD_NOW | RTLD_LOCAL)) return 33;
    auto &objects = OHOS::HDI::ObjectCollector::GetInstance();
    auto stub = objects.GetOrNewObject(api, IGnssInterface::GetDescriptor());
    if (!stub) return 34;
    using Proxy = GN::GnssInterfaceProxy;
    sptr<SessionCallbacks> cb = new SessionCallbacks;
    int enable = Proxy::EnableGnss_(cb, stub);
    printf("uid=1022 enable=%d\n", enable);
    if (enable) return 31;
    int config = Proxy::SetGnssConfigPara_(cfg, stub);
    auto before = monotonicMs();
    int start = config ? -1 : Proxy::StartGnss_(GN::GNSS_START_TYPE_NORMAL, stub);
    printf("config=%d start=%d\n", config, start);
    printf("start_ms=%lld\n", monotonicMs() - before);
    if (!start) sleep(8);
    before = monotonicMs();
    int stop = start ? -1 : Proxy::StopGnss_(GN::GNSS_START_TYPE_NORMAL, stub);
    printf("stop_ms=%lld\n", monotonicMs() - before);
    int disable = Proxy::DisableGnss_(stub);
    printf("stop=%d disable=%d statuses=%u reports=%u peak=%u locations=%u\n",
        stop, disable, cb->statuses.load(), cb->reports.load(), cb->peak.load(), cb->fixes.load());
    return start || stop || disable || cb->statuses != 30 || !cb->reports ? 32 : 0;
}
