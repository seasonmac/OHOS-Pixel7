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
#include <ipc_skeleton.h>
#include <object_collector.h>
#include <v2_0/gnss_interface_proxy.h>

// Count callbacks only. Do not print coordinates, NMEA or satellite IDs.
struct SessionCallbacks final : GN::IGnssCallback {
    std::atomic<unsigned> statuses{0}, reports{0}, fixes{0}, peak{0};
    std::atomic<unsigned> unexpected{0};
    void checkSender()
    {
        if (getuid() == 1000 && OHOS::IPCSkeleton::GetCallingUid() != 1022) ++unexpected;
    }
    int32_t ReportLocation(const GN::LocationInfo &) override { checkSender(); ++fixes; return 0; }
    int32_t ReportGnssWorkingStatus(GN::GnssWorkingStatus s) override
    {
        checkSender();
        if (s < 1 || s > 4) return -1;
        statuses |= 1u << s;
        printf("working_status=%d\n", int(s));
        return 0;
    }
    int32_t ReportSatelliteStatusInfo(const GN::SatelliteStatusInfo &info) override
    {
        checkSender();
        unsigned n = peak.load();
        while (n < info.satellitesNumber && !peak.compare_exchange_weak(n, info.satellitesNumber)) {}
        ++reports;
        puts("star_table=1");
        return 0;
    }
    int32_t ReportNmea(int64_t, const std::string &, int32_t) override { return 0; }
    int32_t ReportGnssCapabilities(uint32_t) override { return 0; }
    int32_t RequestGnssReferenceInfo(GN::GnssRefInfoType) override { return -1; }
    int32_t RequestPredictGnssData() override { return -1; }
    int32_t ReportCachedLocation(const std::vector<GN::LocationInfo> &) override { return -1; }
    int32_t ReportGnssNiNotification(const GN::GnssNiNotificationRequest &) override { return -1; }
};

static int runClient(const sptr<OHOS::IRemoteObject> &, const GN::GnssConfigPara &, bool, bool = false, bool = false, bool = false, unsigned = 8);

static int session(const sptr<IGnssInterface> &api, const GN::GnssConfigPara &cfg, bool serve)
{
    if (setgroups(0, nullptr) || setgid(1022) || setuid(1022) || geteuid() != 1022) return 30;
    // EnableGnss expects the generated callback proxy. Round-trip through
    // both original parcel codecs, even with the implementation local.
    if (!dlopen("/vendor/lib64/liblocation_gnss_stub_2.0.z.so", RTLD_NOW | RTLD_LOCAL)) return 33;
    auto &objects = OHOS::HDI::ObjectCollector::GetInstance();
    auto stub = objects.GetOrNewObject(api, IGnssInterface::GetDescriptor());
    if (!stub) return 34;
    if (serve) {
        printf("server_pid=%d uid=%d\n", getpid(), getuid());
        if (!OHOS::IPCSkeleton::SetContextObject(stub)) return 35;
        puts("binder_ready=1");
        OHOS::IPCSkeleton::JoinWorkThread();
        return 36;
    }
    return runClient(stub, cfg, false);
}

static int runClient(const sptr<OHOS::IRemoteObject> &stub, const GN::GnssConfigPara &cfg, bool dry, bool die, bool hold, bool skipConfig, unsigned waitSeconds)
{
    using Proxy = GN::GnssInterfaceProxy;
    sptr<SessionCallbacks> cb = new SessionCallbacks;
    int enable = Proxy::EnableGnss_(cb, stub);
    printf("uid=%d enable=%d\n", getuid(), enable);
    if (enable) return 31;
    int config = skipConfig ? 0 : Proxy::SetGnssConfigPara_(cfg, stub);
    if (dry) {
        int disable = Proxy::DisableGnss_(stub);
        printf("binder_config=%d disable=%d\n", config, disable);
        if (hold && !config && !disable) {
            puts("old_callback_alive=1");
            for (;;) pause();
        }
        return config || disable || cb->statuses || cb->reports || cb->fixes ? 37 : 0;
    }
    auto before = monotonicMs();
    int start = config ? -1 : Proxy::StartGnss_(GN::GNSS_START_TYPE_NORMAL, stub);
    printf("config=%d start=%d\n", config, start);
    printf("start_ms=%lld\n", monotonicMs() - before);
    if (!start && die) {
        sleep(5);
        printf("abrupt_exit=1 statuses=%u reports=%u unexpected=%u\n",
            cb->statuses.load(), cb->reports.load(), cb->unexpected.load());
        // No explicit Stop, Disable, remote-object destruction, or atexit.
        _exit(cb->statuses == 10 && cb->reports && !cb->unexpected ? 0 : 45);
    }
    if (!start) {
        auto deadline = monotonicMs() + waitSeconds * 1000;
        while (monotonicMs() < deadline) usleep(10000);
        if (waitSeconds != 8) {
            printf("before_stop_seconds=%u statuses=%u reports=%u\n",
                waitSeconds, cb->statuses.load(), cb->reports.load());
        }
    }
    before = monotonicMs();
    int stop = start ? -1 : Proxy::StopGnss_(GN::GNSS_START_TYPE_NORMAL, stub);
    printf("stop_ms=%lld\n", monotonicMs() - before);
    int disable = Proxy::DisableGnss_(stub);
    printf("stop=%d disable=%d statuses=%u reports=%u peak=%u locations=%u\n",
        stop, disable, cb->statuses.load(), cb->reports.load(), cb->peak.load(), cb->fixes.load());
    printf("unexpected_callback_uid=%u\n", cb->unexpected.load());
    return cb->unexpected || start || stop || disable || cb->statuses != 30 || !cb->reports ? 32 : 0;
}

static int binderClient(bool dry, bool die, bool hold)
{
    if (setgroups(0, nullptr) || setgid(1000) || setuid(1000)) return 38;
    auto remote = OHOS::IPCSkeleton::GetContextObject();
    if (!remote || !remote->IsProxyObject()) return 39;
    uint32_t major = 0, minor = 0;
    int rc = GN::GnssInterfaceProxy::GetVersion_(major, minor, remote);
    printf("client_pid=%d binder_version=%u.%u rc=%d\n", getpid(), major, minor, rc);
    if (rc || major != 2 || minor) return 40;
    GN::GnssConfigPara cfg {};
    cfg.gnssBasic.minInterval = 1000;
    cfg.gnssBasic.gnssMode = GN::GNSS_WORKING_MODE_STANDALONE;
    return runClient(remote, cfg, dry, die, hold);
}
