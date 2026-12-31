// Included inside OHOS::AudioStandard's unnamed namespace in renderer_in_server.cpp.
namespace Sa30 {
using PcmFn = void (*)(int, int, unsigned, int, int, short *, unsigned);
using EventFn = void (*)(int, int, unsigned, int);
using HeadFn = void (*)(int, int, unsigned, uint64_t, uint64_t, uint64_t);
using TailFn = bool (*)(int, int, unsigned, int, short *, unsigned);

struct Hooks {
    PcmFn pcm;
    EventFn event;
    HeadFn head;
    TailFn tail;
};

static_assert(sizeof(short) == 2);
static_assert(std::atomic<const Hooks *>::is_always_lock_free);
std::atomic<const Hooks *> hooks{nullptr};

// Only called during renderer creation, before registering the write callback.
// No partial publication or dlclose. A load failure keeps stock audio until restart.
inline bool Init()
{
    static const Hooks bridge = []() -> Hooks {
        void *handle = dlopen("/system/lib64/libsa30_audio.z.so", RTLD_NOW | RTLD_LOCAL);
        if (!handle) {
            return {};
        }
        return {reinterpret_cast<PcmFn>(dlsym(handle, "Sa30Pcm")),
            reinterpret_cast<EventFn>(dlsym(handle, "Sa30AudioEvent")),
            reinterpret_cast<HeadFn>(dlsym(handle, "Sa30Head")),
            reinterpret_cast<TailFn>(dlsym(handle, "Sa30Tail"))};
    }();
    if (!bridge.pcm || !bridge.event) {
        return false;
    }
    hooks.store(&bridge, std::memory_order_release);
    return true;
}

inline int Rate(const AudioProcessConfig &c)
{
    return c.streamInfo.customSampleRate == 0 ? static_cast<int>(c.streamInfo.samplingRate) :
        static_cast<int>(c.streamInfo.customSampleRate);
}

inline bool Target(const AudioProcessConfig &c, unsigned session)
{
    const auto &info = c.streamInfo;
    return c.appInfo.appUid == 20010038 && c.appInfo.appPid > 0 && session != 0 &&
        c.rendererInfo.streamUsage == STREAM_USAGE_MOVIE &&
        c.privacyType == PRIVACY_TYPE_PUBLIC && c.rendererInfo.privacyType == PRIVACY_TYPE_PUBLIC &&
        info.encoding == ENCODING_PCM && info.format == SAMPLE_S16LE && info.channels == 2 &&
        (Rate(c) == 44100 || Rate(c) == 48000);
}

inline void Write(const AudioProcessConfig &c, unsigned session, void *data, size_t bytes, size_t stride)
{
    const Hooks *bridge = hooks.load(std::memory_order_acquire);
    if (!bridge || !Target(c, session) || !data || reinterpret_cast<uintptr_t>(data) % alignof(short) != 0 ||
        stride != 2 * sizeof(short) || !bytes || bytes % stride != 0 || bytes / stride > UINT32_MAX) {
        return;
    }
    bridge->pcm(c.appInfo.appUid, c.appInfo.appPid, session, Rate(c), 2, static_cast<short *>(data),
        static_cast<unsigned>(bytes / stride));
}

inline bool TailAvailable(const AudioProcessConfig &c, unsigned session)
{
    const Hooks *bridge = hooks.load(std::memory_order_acquire);
    return bridge && bridge->tail && Target(c, session) &&
        bridge->tail(c.appInfo.appUid, c.appInfo.appPid, session, Rate(c), nullptr, 0);
}

inline bool Tail(const AudioProcessConfig &c, unsigned session, void *data, size_t bytes, size_t stride)
{
    const Hooks *bridge = hooks.load(std::memory_order_acquire);
    if (!bridge || !bridge->tail || !Target(c, session) || !data ||
        reinterpret_cast<uintptr_t>(data) % alignof(short) || stride != 2 * sizeof(short) ||
        !bytes || bytes % stride || bytes / stride > UINT32_MAX) return false;
    return bridge->tail(c.appInfo.appUid, c.appInfo.appPid, session, Rate(c),
        static_cast<short *>(data), static_cast<unsigned>(bytes / stride));
}

inline void Event(const AudioProcessConfig &c, unsigned session, int event)
{
    const Hooks *bridge = hooks.load(std::memory_order_acquire);
    if (bridge && Target(c, session)) {
        bridge->event(c.appInfo.appUid, c.appInfo.appPid, session, event);
    }
}

inline void Head(const AudioProcessConfig &c, unsigned session, uint64_t pos, uint64_t time, uint64_t latency)
{
    const Hooks *bridge = hooks.load(std::memory_order_acquire);
    if (bridge && bridge->head && Target(c, session)) {
        bridge->head(c.appInfo.appUid, c.appInfo.appPid, session, pos, time, latency);
    }
}
} // namespace Sa30
