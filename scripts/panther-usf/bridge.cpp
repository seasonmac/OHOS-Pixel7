// Pixel 7 USF adapter. Runs under the sensor UID with a private seqpacket socket.
// ABI is pinned to the local factory libraries listed in the runtime manifest.
#include <android/log.h>
#include <atomic>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <sys/socket.h>
#include <unistd.h>

namespace {
struct Packet {
    int32_t type;
    int32_t status;
    int64_t timestamp;
    float data[3];
    uint32_t reserved;
};
static_assert(sizeof(Packet) == 32);
struct Vector {
    const void *vtable;
    const float *values;
    size_t size;
    size_t capacity;
};
struct Channel {
    int type;
    uint64_t handle;
    std::atomic<int64_t> period;
    std::atomic<int64_t> last;
};
Channel channels[] = {{1}, {2}, {22}, {6}};
constexpr int SOCKET_FD = 0;
constexpr auto ROOT = "/vendor/panther_usf";
Channel *Find(unsigned type)
{
    for (auto &c : channels) {
        if (static_cast<unsigned>(c.type) == type) return &c;
    }
    return nullptr;
}

struct Receiver {
    virtual ~Receiver() = default;
    virtual void OnSample(unsigned type, uint64_t, const Vector &v, int64_t time)
    {
        auto *c = Find(type);
        if (!c || !v.values || v.size < 3 || time <= 0) return;
        int64_t period = c->period.load();
        int64_t last = c->last.load();
        if (!period || time <= last || time - last < period * 9 / 10) return;
        Packet p{};
        p.type = c->type;
        p.timestamp = time;
        for (int i = 0; i < 3; ++i) {
            if (!std::isfinite(v.values[i])) return;
            p.data[i] = v.values[i];
        }
        if (send(SOCKET_FD, &p, sizeof(p), MSG_DONTWAIT | MSG_NOSIGNAL) == sizeof(p)) {
            c->last.store(time);
        }
    }
};

using Init = int (*)();
using Create = int (*)(void **, Receiver *);
using Start = int (*)(void *, int, const char *, long, long, int, uint64_t *, unsigned, unsigned, bool);
using Stop = int (*)(void *, uint64_t);
using StoreInit = int (*)(void *);
using Load = int (*)(void *, const char *);

int LoadRegistry(void *lib)
{
    auto table = static_cast<uintptr_t *>(dlsym(lib, "_ZTVN3usf20UsfRegistryStoreFileE"));
    auto setup = reinterpret_cast<StoreInit>(dlsym(lib, "_ZN3usf20UsfRegistryStoreBase4InitEv"));
    auto load = reinterpret_cast<Load>(dlsym(lib, "_ZN3usf20UsfRegistryStoreFile12LoadFromPathEPKc"));
    if (!table || !setup || !load) return 1;
    // Storage for the vendor registry client, retained for the worker lifetime.
    alignas(16) static uintptr_t store[16] = {};
    store[0] = reinterpret_cast<uintptr_t>(table + 2);
    if (setup(store)) return 2;
    if (load(store, "registry") || load(store, "registry/append")) return 3;
    return load(store, "ready.reg");
}

int Run()
{
    if (chdir(ROOT)) return 10;
    auto lib = dlopen("libusf.so", RTLD_NOW);
    if (!lib) return 11;
    auto init = reinterpret_cast<Init>(dlsym(lib, "_ZN3usf12UsfClientMgr4InitEv"));
    auto create = reinterpret_cast<Create>(dlsym(lib, "_ZN3usf6UsfApi6CreateEPPS0_PNS_23UsfApiCallbackInterfaceE"));
    auto start = reinterpret_cast<Start>(dlsym(lib,
        "_ZN3usf10UsfApiImpl13StartSamplingENS_13UsfSensorTypeEPKcllNS_22UsfSensorReportingModeERmjjb"));
    auto stop = reinterpret_cast<Stop>(dlsym(lib, "_ZN3usf10UsfApiImpl12StopSamplingEm"));
    if (!init || !create || !start || !stop || init()) return 12;
    static Receiver receiver;
    void *api = nullptr;
    if (LoadRegistry(lib)) return 13;
    if (create(&api, &receiver) != 0) return 14;
    if (!api) return 15;
    Packet request{};
    while (recv(SOCKET_FD, &request, sizeof(request), 0) == sizeof(request)) {
        auto *c = Find(request.type);
        int64_t period = request.timestamp;
        if (!c || period < 0 || period > 1000000000) return 16;
        int rc = 0;
        if (!period && c->handle) {
            c->period.store(0);
            rc = stop(api, c->handle);
            if (!rc) c->handle = 0;
        } else if (period && !c->handle) {
            uint64_t id = 0;
            rc = start(api, c->type, nullptr, 20000000, 0, 1, &id, 0, 0, false);
            if (!rc) c->handle = id;
        }
        if (!rc) c->period.store(period);
        Packet ack{};
        ack.type = -c->type;
        ack.status = rc;
        if (send(SOCKET_FD, &ack, sizeof(ack), MSG_NOSIGNAL) != sizeof(ack)) break;
    }
    for (auto &c : channels) if (c.handle) stop(api, c.handle);
    return 0;
}
} // namespace

int main()
{
    // USF starts background threads. Close all process resources together on exit.
    _exit(Run());
}
