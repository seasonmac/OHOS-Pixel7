// CP2A arm64 bounded sequential requests. Only camera_preview maps the result into a sealed-size memfd.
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
#include <sys/mman.h>
#include "nv12_fd.h"
#include "nv12_sequence.h"
#include "nv12_pool.h"
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <mutex>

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
static_assert(nv12::Returns::limit == nv12::Sequence::bufferLimit);
struct State {
    void *session = nullptr, *hal = nullptr, *native = nullptr;
    std::mutex captureMutex, callbackMutex;
    nv12::Sequence sequence;
    uint32_t current = 0;
    uint32_t partialCount = 0, partial = 0;
    std::atomic<unsigned> phase{0};

    void fail(const char *source, unsigned frame, unsigned detail) {
        if (!error.exchange(true)) {
            std::fprintf(stderr, "hwl callback_failure source=%s frame=%u current=%u phase=%u partial=%u/%u detail=%u\n",
                         source, frame, current, phase.load(), partial, partialCount, detail);
        }
    }
    std::atomic<bool> error{false}, ready{false};
    std::atomic<unsigned> output{0};
    std::atomic<unsigned> available{0}, issued{0};
    nv12::Returns returns;
    std::condition_variable changed;
    std::atomic<uint64_t> timestamp{0};
    static constexpr unsigned limit = nv12::Returns::limit;
    AHardwareBuffer *memory[limit]{};
    Buffer pool[limit]{};
    void (*release)(AHardwareBuffer *) = nullptr;
    ~State() {
        for (auto *ptr : memory) if (ptr) release(ptr);
        if (native) dlclose(native);
    }

    bool arm(uint32_t frame, unsigned count, bool managed) {
        std::lock_guard<std::mutex> guard(callbackMutex);
        if (current || error) return false;
        current = frame;
        partial = 0;
        phase = 1;
        ready = false;
        output = 0;
        timestamp = 0;
        returns.Clear();
        issued = managed ? 0 : 1;
        available = managed ? count : 0;
        return true;
    }

    void awaitOutput(const panther::Deadline &frameBudget) {
        std::unique_lock<std::mutex> guard(callbackMutex);
        changed.wait_for(guard, std::chrono::milliseconds(std::min(2500, frameBudget.Remaining())),
            [&] { return error || (timestamp && ready && (!partialCount || partial == partialCount)); });
    }

    bool drain(const panther::Deadline &frameBudget, unsigned &mask) {
        panther::Deadline deadline(std::min(1850, frameBudget.Remaining()));
        {
            std::unique_lock<std::mutex> guard(callbackMutex);
            available = 0;
            changed.wait_for(guard, std::chrono::milliseconds(deadline.Remaining()),
                [&] { return returns.Complete(issued); });
            current = 0; // Freeze the return set before waiting outside the lock.
            mask = returns.Mask();
        }
        const bool all = returns.Complete(issued);
        return returns.Wait(deadline) && all && !error && frameBudget.Remaining() > 0;
    }

    bool reclaim(const Buffer &buffer) {
        if (!current || buffer.stream != 0) return false;
        if (buffer.release && (buffer.release->fds != 1 || buffer.release->ints != 0 ||
            buffer.release->fd < 0)) return false;
        return returns.Add(buffer.id, issued, buffer.release ? buffer.release->fd : -1);
    }
    void returned(const Result *result) {
        std::lock_guard<std::mutex> guard(callbackMutex);
        if (!result || !current || result->frame != current) {
            fail("result", result ? result->frame : 0, result ? result->partial : 0);
            changed.notify_all();
            return;
        }
        if (partialCount && result->settings) {
            if (!result->partial || result->partial > partialCount) fail("partial", result->frame, result->partial);
            else partial = std::max(partial, result->partial);
        }
        for (const auto &out : result->outputs) {
            if (!reclaim(out) || out.status || output.exchange(static_cast<unsigned>(out.id))) {
                fail("output", result->frame, out.status);
            } else {
                ready = true;
            }
        }
        changed.notify_all();
    }
    void notified(const Notice &n) {
        std::lock_guard<std::mutex> guard(callbackMutex);
        if (n.type == 1 && current && n.frame == current && n.timestamp > 0 && !timestamp) timestamp = n.timestamp;
        else fail("notice", n.frame, n.type);
        changed.notify_all();
    }
};
std::shared_ptr<State> state;
}

#ifdef HWL_KIT_STREAM
// The worker checks the loaded allocator before publishing readiness, so
// an older eight-request plugin cannot fail halfway through a live stream.
extern "C" unsigned camera_stream_limit()
{
    return nv12::Sequence::frameLimit;
}
#endif

extern "C" int camera_callbacks(void *hal, void *session)
{
    if (state || !hal || !session) return 65;
    using Attach = void (*)(void *, const Callbacks &, const void *);
    auto attach = reinterpret_cast<Attach>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession18SetSessionCallbackERKNS0_27CameraDeviceSessionCallbackERKNS0_15ThermalCallbackE"));
    if (!destroy) destroy = reinterpret_cast<void (*)(void *)>(dlsym(hal,
        "_ZN7android17google_camera_hal17HalCameraMetadataD0Ev"));
    if (!attach || !destroy) return 65;
    auto s = state = std::make_shared<State>();
    s->session = session;
    s->hal = hal;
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
        std::lock_guard<std::mutex> guard(s->callbackMutex);
        if (!out || needs.size() != 1 || needs[0].stream || !needs[0].count) {
            s->fail("request", s->current, needs.size());
            s->changed.notify_all();
            return 3;
        }
        const unsigned n = needs[0].count;
        const unsigned first = s->issued.load(), limit = s->available.load();
        if (first > limit || n > limit - first) {
            out->push_back({0, 2, {}});
            return 1;
        }
        s->issued = first + n;
        out->push_back({0, 0, Buffers(s->pool + first, s->pool + first + n)});
        return 0;
    };
    callbacks.returned = [s](const Buffers &unused) {
        // Prefetched buffers returned unused are not capture results.
        std::lock_guard<std::mutex> guard(s->callbackMutex);
        for (const auto &b : unused) if (!s->reclaim(b)) s->fail("unused", s->current, b.id);
        s->changed.notify_all();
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

#ifdef HWL_KIT_STREAM
extern "C" int camera_stream_callbacks(void *hal, void *session, unsigned count)
{
    if (!count || count > 32) return 65;
    int rc = camera_callbacks(hal, session);
    if (rc) return rc;
    std::lock_guard<std::mutex> guard(state->callbackMutex);
    state->partialCount = count;
    return 0;
}
#endif

// Keep callbacks and hardware buffers alive until after the session destructor.
extern "C" int camera_finish_checked()
{
    auto s = std::move(state);
    if (!s) return 0; // A diagnostic may close before configuring streams.
    // Session destruction can deliver a final callback. Do not silently drop
    // a duplicate return or late HAL error when switching to the next lens.
    std::lock_guard<std::mutex> captureGuard(s->captureMutex);
    std::lock_guard<std::mutex> callbackGuard(s->callbackMutex);
    return s->current || s->error || !s->sequence.idle() ? 74 : 0;
}

static int capture(void *hal, void *session, unsigned id, uint64_t usage, bool managed, unsigned maximum,
    uint8_t *destination, uint64_t *timestamp)
{
    auto s = state;
    if (!s || hal != s->hal || session != s->session) return 66;
    std::unique_lock<std::mutex> guard(s->captureMutex, std::try_to_lock);
    if (!guard || s->error) return 74;
    const auto frame = s->sequence.begin(id, usage, managed, maximum, destination != nullptr);
    if (!frame) return 74;
    using Defaults = int (*)(void *, int, Meta *);
    using Submit = int (*)(void *, const std::vector<Request> &, uint32_t *);
    using Flush = int (*)(void *);
    auto defaults = reinterpret_cast<Defaults>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession31ConstructDefaultRequestSettingsENS0_15RequestTemplateEPNSt3__110unique_ptrINS0_17HalCameraMetadataENS3_14default_deleteIS5_EEEE"));
    auto submit = reinterpret_cast<Submit>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession21ProcessCaptureRequestERKNSt3__16vectorINS0_14CaptureRequestENS2_9allocatorIS4_EEEEPj"));
    auto flush = reinterpret_cast<Flush>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession5FlushEv"));
    if (!s->native) s->native = dlopen("libnativewindow.so", RTLD_NOW | RTLD_LOCAL);
    void *native = s->native;
    if (!native || !defaults || !submit || !flush) return 66;
    using Allocate = int (*)(const AHardwareBuffer_Desc *, AHardwareBuffer **);
    using Handle = const void *(*)(const AHardwareBuffer *);
    auto allocate = reinterpret_cast<Allocate>(dlsym(native, "AHardwareBuffer_allocate"));
    auto handle = reinterpret_cast<Handle>(dlsym(native, "AHardwareBuffer_getNativeHandle"));
    if (!s->release) s->release = reinterpret_cast<decltype(s->release)>(dlsym(native, "AHardwareBuffer_release"));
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
    // Preserve the AHardwareBuffer/ID association for the entire HAL session.
    for (unsigned i = 0; frame == 1 && i < count; ++i) {
        rc = allocate(&desc, &s->memory[i]);
        if (rc || !s->memory[i]) break;
        s->pool[i].handle = handle(s->memory[i]);
        s->pool[i].id = i + 1;
        if (!s->pool[i].handle) return 69;
    }
    std::fprintf(stderr, "hwl buffer id=%u allocation=%d managed=%d\n", id, rc, managed);
    if (rc || !s->memory[count-1]) return 68;
    if (!s->arm(frame, count, managed)) return 74;
    std::vector<Request> requests(1);
    auto &request = requests.front();
    request.frame = frame;
    rc = defaults(session, 1, &request.settings); // TEMPLATE_PREVIEW
    if (rc || !request.settings) return 70;
    request.outputs.push_back(managed ? Buffer{} : s->pool[0]);
    uint32_t accepted = 0;
    // Reserve time for mapping and transferring before the 10s peer deadline.
    panther::Deadline frameBudget(7500);
    rc = submit(session, requests, &accepted);
    std::fprintf(stderr, "hwl request id=%u rc=%d accepted=%u\n", id, rc, accepted);
    if (!rc && accepted == 1) s->awaitOutput(frameBudget);
    s->phase = 2;
    int flushed = flush(session);
    s->phase = 3;
    unsigned mask = 0;
    const bool complete = s->drain(frameBudget, mask);
    std::fprintf(stderr, "hwl pool id=%u capacity=%u issued=%u returned_mask=%u\n", id, count,
                 s->issued.load(), mask);
    if (!complete) {
        std::fprintf(stderr, "hwl drain failed id=%u frame=%u output=%u remaining_ms=%d\n",
            id, frame, s->output.load(), frameBudget.Remaining());
    }
    const bool finalResult = !s->partialCount || s->partial == s->partialCount;
    if (!finalResult) std::fprintf(stderr, "hwl incomplete_metadata frame=%u partial=%u/%u\n",
                                  frame, s->partial, s->partialCount);
    bool ok = finalResult && !rc && accepted == 1 && !flushed && !s->error && s->timestamp && s->ready && complete;
    std::fprintf(stderr, "hwl frame id=%u count=%d timestamp_ns=%llu ready=%d error=%d flush=%d\n",
                 id, ok, static_cast<unsigned long long>(s->timestamp.load()), s->ready.load(),
                 s->error.load(), flushed);
    if (!ok) return complete ? 71 : 75;
    if (!destination) return s->sequence.complete(s->timestamp.load()) ? 0 : 80;
    const unsigned result = s->output.load();
    const unsigned issued = s->issued.load();
    if (!result || result > issued || issued > count || mask != (1u << issued) - 1) return 75;
    auto lock = reinterpret_cast<decltype(&AHardwareBuffer_lockPlanes)>(dlsym(native, "AHardwareBuffer_lockPlanes"));
    auto unlock = reinterpret_cast<decltype(&AHardwareBuffer_unlock)>(dlsym(native, "AHardwareBuffer_unlock"));
    auto *buffer = s->memory[result - 1];
    AHardwareBuffer_Planes planes{};
    if (!lock || !unlock || !buffer ||
        lock(buffer, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, -1, nullptr, &planes) != 0) return 76;
    bool copied = nv12::pack(planes, destination, nv12::size);
    // A null fence requests synchronous unlock.
    if (unlock(buffer, nullptr) || !copied || s->error) return 77;
    if (!s->sequence.complete(s->timestamp.load())) return 80;
    *timestamp = s->timestamp.load();
    return 0;
}

extern "C" int camera_frame(void *hal, void *session, unsigned id, uint64_t usage, bool managed, unsigned maximum)
{
    return capture(hal, session, id, usage, managed, maximum, nullptr, nullptr);
}

extern "C" int camera_preview(void *hal, void *session, unsigned id, uint64_t usage, bool managed,
    unsigned maximum, int fd, uint64_t *timestamp)
{
    if (!timestamp) return 78;
    *timestamp = 0;
    if (!hal || !session || id > 1 || !nv12::validTarget(fd)) return 78;
    void *map = mmap(nullptr, nv12::size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED) return 79;
    uint64_t shutter = 0;
    int rc = capture(hal, session, id, usage, managed, maximum, static_cast<uint8_t *>(map), &shutter);
    if (rc) memset(map, 0, nv12::size);
    if (munmap(map, nv12::size)) return 79;
    if (!rc) *timestamp = shutter;
    return rc;
}
