// Standalone USF diagnostic for panther. The existing system owns the registry.
#define main bridge_main
#include "bridge.cpp"
#undef main

namespace {
struct Optical {
    virtual ~Optical() = default;
    std::atomic<unsigned> counts[49]{};
    virtual void OnSample(unsigned type, uint64_t, const Vector &v, int64_t time)
    {
        if (type != 3 && type != 9 && type != 48 && type != 22) return;
        if (!v.values || v.size == 0 || v.size > 64 || time <= 0) return;
        unsigned n = counts[type]++;
        if (n > 4 && n % 10 != 0) return;
        flockfile(stdout);
        printf("sample %u %u %lld %zu", type, n, (long long)time, v.size);
        for (size_t i = 0; i < v.size && i < 5; ++i) printf(" %.5f", v.values[i]);
        puts("");
        funlockfile(stdout);
    }
};

int Inspect()
{
    setbuf(stdout, nullptr);
    alarm(20);
    if (chdir(ROOT)) return 10;
    auto lib = dlopen("libusf.so", RTLD_NOW);
    if (!lib) return 11;
    auto init = reinterpret_cast<Init>(dlsym(lib, "_ZN3usf12UsfClientMgr4InitEv"));
    auto create = reinterpret_cast<int (*)(void **, Optical *)>(dlsym(lib,
        "_ZN3usf6UsfApi6CreateEPPS0_PNS_23UsfApiCallbackInterfaceE"));
    auto start = reinterpret_cast<Start>(dlsym(lib,
        "_ZN3usf10UsfApiImpl13StartSamplingENS_13UsfSensorTypeEPKcllNS_22UsfSensorReportingModeERmjjb"));
    auto stop = reinterpret_cast<Stop>(dlsym(lib, "_ZN3usf10UsfApiImpl12StopSamplingEm"));
    if (!init || !create || !start || !stop || init()) return 12;
    static Optical receiver;
    void *api = nullptr;
    if (create(&api, &receiver) || !api) return 13;
    int types[] = {22, 9, 3, 48};
    uint64_t handles[49]{};
    bool started[49]{};
    int result = 0;
    for (int type : types) {
        uint64_t handle = 0;
        int rc = start(api, type, nullptr, 100000000, 0, (type == 22 || type == 9) ? 1 : 2, &handle, 0, 0, false);
        printf("start %d %d\n", type, rc);
        if (!rc) { handles[type] = handle; started[type] = true; }
        else result = 14;
    }
    sleep(6);
    for (int type : types) {
        if (started[type]) {
            int rc = stop(api, handles[type]);
            printf("stop %d %d\n", type, rc);
            if (rc) result = 15;
        }
        printf("count %d %u\n", type, receiver.counts[type].load());
        if (!receiver.counts[type]) result = 16;
    }
    return result;
}
}

int main()
{
    _exit(Inspect());
}
