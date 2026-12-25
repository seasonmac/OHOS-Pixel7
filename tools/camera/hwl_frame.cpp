// CP2A arm64 single preview request. No pixel mapping or storage.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __1
#include <android/hardware_buffer.h>
#include <atomic>
#include <cerrno>
#include <cstdio>
#include <functional>
#include <memory>
#include <poll.h>
#include <unistd.h>
#include <unordered_map>
#include <vector>
#include <dlfcn.h>

namespace {
struct Fence { int version, fds, ints, fd; };
struct Buffer {
    int32_t stream = 0;
    uint64_t id = 0;
    const void *handle = nullptr;
    uint32_t status = 0;
    const Fence *acquire = nullptr, *release = nullptr;
};
using Buffers = std::vector<Buffer>;
struct Metadata;
static void (*destroy)(void *);
struct Delete {
    void operator()(Metadata *p) const { destroy(p); }
};
using Meta = std::unique_ptr<Metadata, Delete>;
struct Request {
    uint32_t frame = 1;
    Meta settings;
    Buffers inputs;
    std::vector<Meta> input_metadata;
    Buffers outputs;
    std::unordered_map<uint32_t, Meta> physical;
    uint32_t width = 0, height = 0;
};
struct Physical { uint32_t id; Meta data; };
struct Result {
    uint32_t frame;
    Meta settings;
    Buffers outputs, inputs;
    uint32_t partial;
    std::vector<Physical> physical;
};
using Reply = std::unique_ptr<Result>;
struct Notice {
    uint32_t frame, detail;
    uint64_t timestamp;
    unsigned char rest[32];
    uint8_t type;
};
struct Need { int32_t stream; uint32_t count; };
struct Granted { int32_t stream; alignas(8) uint32_t error; Buffers buffers; };
struct Callbacks {
    std::function<void(Reply)> result;
    std::function<void(std::vector<Reply>)> batch;
    std::function<void(const Notice &)> notify;
    std::function<void(const std::vector<Notice> &)> notices;
    std::function<uint32_t(const std::vector<Need> &, std::vector<Granted> *)> request;
    std::function<void(const Buffers &)> returned;
    std::function<void(uint32_t, const void *)> pending;
};
static_assert(sizeof(Callbacks) == 7 * 48 && sizeof(Request) == 136 && sizeof(Result) == 96);
static_assert(sizeof(Buffer) == 48 && sizeof(Notice) == 56 && sizeof(Granted) == 40);
struct State {
    std::atomic<bool> error{false}, ready{false};
    std::atomic<unsigned> available{0}, issued{0}, returned_mask{0};
    std::atomic<uint64_t> timestamp{0};
    static constexpr unsigned limit = 8;
    AHardwareBuffer *memory[limit]{};
    Buffer pool[limit]{};
    void (*release)(AHardwareBuffer *) = nullptr;
    ~State() { for (auto *ptr : memory) if (ptr) release(ptr); }

    bool reclaim(const Buffer &buffer) {
        if (buffer.stream != 0 || !buffer.id || buffer.id > issued || buffer.id > limit) return false;
        unsigned bit = 1u << (buffer.id - 1);
        if (returned_mask.fetch_or(bit) & bit) return false;
        if (!buffer.release) return true;
        if (buffer.release->fds != 1 || buffer.release->ints != 0) return false;
        pollfd fd{buffer.release->fd, POLLIN, 0};
        return fd.fd >= 0 && poll(&fd, 1, 850) == 1 && (fd.revents & POLLIN);
    }
    void returned(const Result *result) {
        if (!result || result->frame != 1) { error = true; return; }
        for (const auto &out : result->outputs) {
            if (out.status || !reclaim(out) || ready.exchange(true)) error = true;
        }
    }
    void notified(const Notice &n) {
        if (n.type == 1 && n.frame == 1 && n.timestamp > 0) timestamp = n.timestamp;
        else error = true;
    }
};
std::shared_ptr<State> state;
}

extern "C" int camera_callbacks(void *hal, void *session)
{
    using Attach = void (*)(void *, const Callbacks &, const void *);
    auto attach = reinterpret_cast<Attach>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession18SetSessionCallbackERKNS0_27CameraDeviceSessionCallbackERKNS0_15ThermalCallbackE"));
    if (!destroy) destroy = reinterpret_cast<void (*)(void *)>(dlsym(hal,
        "_ZN7android17google_camera_hal17HalCameraMetadataD0Ev"));
    if (!attach || !destroy) return 65;
    auto s = state = std::make_shared<State>();
    Callbacks callbacks{};
    callbacks.result = [s](Reply reply) { s->returned(reply.get()); };
    callbacks.batch = [s](std::vector<Reply> batch) {
        for (const auto &r : batch) s->returned(r.get());
    };
    callbacks.notify = [s](const Notice &msg) { s->notified(msg); };
    callbacks.notices = [s](const std::vector<Notice> &batch) {
        for (const auto &n : batch) s->notified(n);
    };
    callbacks.request = [s](const std::vector<Need> &needs, std::vector<Granted> *out) -> uint32_t {
        if (!out || needs.size() != 1 || needs[0].stream || !needs[0].count) {
            s->error = true;
            return 3;
        }
        const unsigned n = needs[0].count;
        unsigned first = s->issued.load();
        do {
            unsigned limit = s->available.load();
            if (first > limit || n > limit - first) {
                out->push_back({0, 2, {}});
                return 1;
            }
        } while (!s->issued.compare_exchange_weak(first, first + n));
        out->push_back({0, 0, Buffers(s->pool + first, s->pool + first + n)});
        return 0;
    };
    callbacks.returned = [s](const Buffers &unused) {
        // Prefetched buffers returned unused are not capture results.
        for (const auto &b : unused) if (!s->reclaim(b)) s->error = true;
    };
    // CP2A SetSessionCallback calls registration unconditionally. The
    // isolated HAL has no Android thermal service. Never report a temperature.
    struct Temperature;
    using Notify = std::function<void(const Temperature &)>;
    struct Thermal {
        std::function<int32_t(Notify, bool, int32_t)> subscribe;
        std::function<void()> unsubscribe;
    } thermal{
        [](Notify, bool, int32_t) { return -ENOSYS; },
        [] {}
    };
    attach(session, callbacks, &thermal);
    return 0;
}

// Keep callbacks and hardware buffers alive until after the session destructor.
extern "C" void camera_finish()
{
    state.reset();
}

extern "C" int camera_frame(void *hal, void *session, unsigned id, uint64_t usage, bool managed, unsigned maximum)
{
    using Defaults = int (*)(void *, int, Meta *);
    using Submit = int (*)(void *, const std::vector<Request> &, uint32_t *);
    using Flush = int (*)(void *);
    auto defaults = reinterpret_cast<Defaults>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession31ConstructDefaultRequestSettingsENS0_15RequestTemplateEPNSt3__110unique_ptrINS0_17HalCameraMetadataENS3_14default_deleteIS5_EEEE"));
    auto submit = reinterpret_cast<Submit>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession21ProcessCaptureRequestERKNSt3__16vectorINS0_14CaptureRequestENS2_9allocatorIS4_EEEEPj"));
    auto flush = reinterpret_cast<Flush>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession5FlushEv"));
    void *native = dlopen("libnativewindow.so", RTLD_NOW | RTLD_LOCAL);
    if (!native || !defaults || !submit || !flush || !state) return 66;
    using Allocate = int (*)(const AHardwareBuffer_Desc *, AHardwareBuffer **);
    using Handle = const void *(*)(const AHardwareBuffer *);
    auto allocate = reinterpret_cast<Allocate>(dlsym(native, "AHardwareBuffer_allocate"));
    auto handle = reinterpret_cast<Handle>(dlsym(native, "AHardwareBuffer_getNativeHandle"));
    auto s = state;
    s->release = reinterpret_cast<decltype(s->release)>(dlsym(native, "AHardwareBuffer_release"));
    if (!allocate || !handle || !s->release || (usage & AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT)) return 67;
    AHardwareBuffer_Desc desc{};
    desc.width = 640;
    desc.height = 480;
    desc.layers = 1;
    desc.format = AHARDWAREBUFFER_FORMAT_Y8Cb8Cr8_420;
    desc.usage = usage | AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN;
    // The managed stream can prefetch several buffers for one request.
    const unsigned count = managed ? maximum : 1;
    if (!count || count > State::limit) return 68;
    int rc = 0;
    for (unsigned i = 0; i < count; ++i) {
        rc = allocate(&desc, &s->memory[i]);
        if (rc || !s->memory[i]) break;
        s->pool[i].handle = handle(s->memory[i]);
        s->pool[i].id = i + 1;
        if (!s->pool[i].handle) return 69;
    }
    std::fprintf(stderr, "hwl buffer id=%u allocation=%d managed=%d\n", id, rc, managed);
    if (rc || !s->memory[count-1]) return 68;
    if (managed) s->available = count;
    else s->issued = 1;
    std::vector<Request> requests(1);
    auto &request = requests.front();
    rc = defaults(session, 1, &request.settings); // TEMPLATE_PREVIEW
    if (rc || !request.settings) return 70;
    request.outputs.push_back(managed ? Buffer{} : s->pool[0]);
    uint32_t accepted = 0;
    rc = submit(session, requests, &accepted);
    std::fprintf(stderr, "hwl request id=%u rc=%d accepted=%u\n", id, rc, accepted);
    if (!rc && accepted == 1) {
        for (int i = 0; i < 250 && !s->error && !(s->timestamp && s->ready); ++i) usleep(10000);
    }
    int flushed = flush(session);
    std::fprintf(stderr, "hwl pool id=%u capacity=%u issued=%u returned_mask=%u\n", id, count,
                 s->issued.load(), s->returned_mask.load());
    bool ok = !rc && accepted == 1 && !flushed && !s->error && s->timestamp && s->ready;
    std::fprintf(stderr, "hwl frame id=%u count=%d timestamp_ns=%llu ready=%d error=%d flush=%d\n",
                 id, ok, static_cast<unsigned long long>(s->timestamp.load()), s->ready.load(),
                 s->error.load(), flushed);
    return ok ? 0 : 71;
}
