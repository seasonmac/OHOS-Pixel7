// CP2A arm64 HWL. Frame requests require explicit HWL_FRAME.
#pragma once
#include <camera/NdkCameraMetadataTags.h>
#include <cstddef>
#ifdef HWL_BRIDGE
#include "bridge/worker.h"
#endif
#ifdef HWL_CONFIGURE
#include "hwl_configure.h"
#endif

// libcamera_metadata.so camera_metadata_ro_entry (index is size_t on Android).
struct HwlEntry {
    size_t index;
    uint32_t tag;
    uint8_t type;
    size_t count;
    union {
        const uint8_t *bytes;
        const int32_t *ints;
    } data;
};
static_assert(sizeof(HwlEntry) == 32 && offsetof(HwlEntry, data) == 24);

static int characteristics(void *metadata, unsigned id, void *utils, unsigned *partialCount)
{
    using Get = int (*)(const void *, uint32_t, HwlEntry *);
    using Count = size_t (*)(const void *);
    auto get = reinterpret_cast<Get>(dlsym(utils,
        "_ZNK7android17google_camera_hal17HalCameraMetadata3GetEjP24camera_metadata_ro_entry"));
    auto count = reinterpret_cast<Count>(dlsym(utils,
        "_ZNK7android17google_camera_hal17HalCameraMetadata13GetEntryCountEv"));
    if (!get || !count) return 33;
#ifdef HWL_KIT_STREAM
    HwlEntry parts{};
    if (get(metadata, ACAMERA_REQUEST_PARTIAL_RESULT_COUNT, &parts) || parts.type != 1 ||
        parts.count != 1 || !parts.data.ints || *parts.data.ints < 1 || *parts.data.ints > 32) return 34;
    *partialCount = static_cast<unsigned>(*parts.data.ints);
    std::fprintf(stderr, "hwl partial_count id=%u count=%u\n", id, *partialCount);
#else
    (void)partialCount;
#endif
    HwlEntry facing{}, angle{}, active{}, streams{};
    int a = get(metadata, ACAMERA_LENS_FACING, &facing);
    int b = get(metadata, ACAMERA_SENSOR_ORIENTATION, &angle);
    int c = get(metadata, ACAMERA_SENSOR_INFO_ACTIVE_ARRAY_SIZE, &active);
    int d = get(metadata, ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS, &streams);
    std::fprintf(stderr, "hwl tags id=%u rc=%d/%d/%d/%d\n", id, a, b, c, d);
    if (a || b || c || d || facing.type || facing.count != 1 || !facing.data.bytes ||
        angle.type != 1 || angle.count != 1 || !angle.data.ints ||
        active.type != 1 || active.count != 4 || !active.data.ints ||
        streams.type != 1 || !streams.count || streams.count > 16384 || streams.count % 4 ||
        !streams.data.ints) return 34;
    const auto *area = active.data.ints;
    size_t outputs = 0;
    for (size_t j = 0; j < streams.count; j += 4) {
        if (streams.data.ints[j + 3] == ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS_OUTPUT)
            ++outputs;
    }
    std::fprintf(stderr, "hwl metadata id=%u facing=%u orientation=%d active=%d,%d,%d,%d entries=%zu streams=%zu\n",
        id, static_cast<unsigned>(*facing.data.bytes), *angle.data.ints, area[0], area[1],
        area[2], area[3], count(metadata), outputs);
    for (size_t j = 0; j < streams.count; j += 4) {
        const auto *s = streams.data.ints + j;
        if (s[3] == ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS_OUTPUT)
            std::fprintf(stderr, "hwl output id=%u format=%d size=%dx%d\n", id, s[0], s[1], s[2]);
    }
    return outputs ? 0 : 35;
}

// CP2A CameraProvider::Create (0x301e0) consumes a pointer to the HWL
// unique_ptr in x0 and returns an owning unique_ptr indirectly through x8.
// A non-trivial destructor selects this ABI. The process exits with the
// provider still alive, avoiding teardown races with its worker threads.
struct ProviderResult {
    void *ptr;
    ~ProviderResult() {}
};

static int inspect_hwl_devices(void *provider, const std::vector<unsigned> &ids)
{
    using Wrap = ProviderResult (*)(void **);
    using Create = int (*)(void *, unsigned, void **);
    using Get = int (*)(void *, void **);
    using Destroy = void (*)(void *);
    void *hal = dlopen("libgooglecamerahal.so", RTLD_NOW | RTLD_LOCAL);
    if (!hal) {
        std::fprintf(stderr, "hwl google camera HAL unavailable %s\n", dlerror());
        return 29;
    }
    auto wrap = reinterpret_cast<Wrap>(dlsym(hal,
        "_ZN7android17google_camera_hal14CameraProvider6CreateENSt3__110unique_ptrINS0_17CameraProviderHwlENS2_14default_deleteIS4_EEEE"));
    auto create = reinterpret_cast<Create>(dlsym(hal,
        "_ZN7android17google_camera_hal14CameraProvider18CreateCameraDeviceEjPNSt3__110unique_ptrINS0_12CameraDeviceENS2_14default_deleteIS4_EEEE"));
    auto get = reinterpret_cast<Get>(dlsym(hal,
        "_ZN7android17google_camera_hal12CameraDevice24GetCameraCharacteristicsEPNSt3__110unique_ptrINS0_17HalCameraMetadataENS2_14default_deleteIS4_EEEE"));
    auto destroy_device = reinterpret_cast<Destroy>(
        dlsym(hal, "_ZN7android17google_camera_hal12CameraDeviceD0Ev"));
    auto destroy_metadata = reinterpret_cast<Destroy>(
        dlsym(hal, "_ZN7android17google_camera_hal17HalCameraMetadataD0Ev"));
    if (!wrap || !create || !get || !destroy_device || !destroy_metadata) return 30;
#ifdef HWL_SESSION
    // CP2A libgooglecamerahal.so 0x1e780 takes CameraDevice* in x0 and
    // unique_ptr<CameraDeviceSession>* in x1. Its D0 entry is at 0x23980.
    auto open_session = reinterpret_cast<Get>(dlsym(hal,
        "_ZN7android17google_camera_hal12CameraDevice25CreateCameraDeviceSessionEPNSt3__110unique_ptrINS0_19CameraDeviceSessionENS2_14default_deleteIS4_EEEE"));
    auto destroy_session = reinterpret_cast<Destroy>(
        dlsym(hal, "_ZN7android17google_camera_hal19CameraDeviceSessionD0Ev"));
    if (!open_session || !destroy_session) return 37;
#endif
    // Initialize registers the real vendor tags and obtains the allocator
    // before exposing CameraDevice::GetCameraCharacteristics.
    auto wrapped = wrap(&provider);
    std::fprintf(stderr, "hwl wrapped valid=%d moved=%d\n", wrapped.ptr != nullptr, !provider);
    if (!wrapped.ptr || provider) return 32;
#ifdef HWL_BRIDGE
    if (!panther::connected()) return 80;
#ifdef HWL_KIT_CP2A
    static_assert(HWL_PREVIEW_COUNT == panther::KitRun::maximum);
#ifdef HWL_KIT_STREAM
    void *allocator = dlopen("/vendor/panther/hwl-allocator.so", RTLD_NOW | RTLD_NOLOAD);
    if (!allocator) return 72;
    auto streamLimit = reinterpret_cast<unsigned (*)()>(dlsym(allocator, "camera_stream_limit"));
    const bool matched = streamLimit && streamLimit() == panther::KitRun::maximum;
    dlclose(allocator);
    if (!matched) return 73;
#endif
    if (!panther::sendReady(true)) return 80;
    panther::KitRun run;
#else
    bool closedOnce = false;
#endif
    for (;;) {
        panther::Packet req {};
        auto command = panther::nextCommand(req);
#ifndef HWL_KIT_CP2A
        if (closedOnce && command == panther::Command::Eof) break;
#endif
        if (command != panther::Command::Packet || req.op != 1) return 81;
        unsigned id = req.id;
#ifdef HWL_KIT_CP2A
        if (!run.Open(id)) return 82;
#endif
        if (ids.size() != 2 || (ids[0] != id && ids[1] != id)) return 82;
#else
    for (unsigned id : ids) {
#endif
        void *device = nullptr;
        int rc = create(wrapped.ptr, id, &device);
        std::fprintf(stderr, "hwl device id=%u rc=%d valid=%d\n", id, rc, device != nullptr);
        if (rc || !device) return 31;
        void *metadata = nullptr;
        rc = get(device, &metadata);
        std::fprintf(stderr, "hwl characteristics id=%u rc=%d valid=%d\n", id, rc, metadata != nullptr);
        unsigned partialCount = 0;
        int result = rc || !metadata ? 36 : characteristics(metadata, id, hal, &partialCount);
        if (metadata) destroy_metadata(metadata);
#ifdef HWL_SESSION
        if (!result) {
            void *session = nullptr;
            std::fprintf(stderr, "hwl session begin id=%u\n", id);
            rc = open_session(device, &session);
            std::fprintf(stderr, "hwl session id=%u rc=%d valid=%d\n", id, rc, session != nullptr);
            if (rc || !session) result = 38;
#ifdef HWL_BRIDGE
            if (!result && (!panther::sendPacket({panther::magic, 1, id, 1}) ||
                !panther::sessionCommand(req, id))) result = 83;
#ifdef HWL_CONFIGURE
            if (!result && req.op == 3) {
                uint32_t limit = 0;
#ifdef HWL_PREVIEW
                PreviewRequest preview;
                preview.partialCount = partialCount;
                result = configure(hal, session, id, &limit, &preview);
#else
                result = configure(hal, session, id, &limit);
#endif
                if (!result && (limit > 8 || !panther::sendPacket({panther::magic, 3, id, limit}) ||
                    !panther::sessionCommand(req, id))) result = 86;
#ifdef HWL_PREVIEW
                for (unsigned n = 0; !result && req.op == 4 && n < HWL_PREVIEW_COUNT; ++n) {
                    bool sent = panther::producePreview(id, [&](int fd, uint64_t *timestamp) {
                        int status = preview.capture(hal, session, id, preview.usage, preview.managed,
                                                     limit, fd, timestamp);
                        std::fprintf(stderr, "bridge transfer=%u rc=%d\n", id, status);
                        return status == 0;
                    });
#ifdef HWL_KIT_CP2A
                    if (sent && !run.Delivered(id)) sent = false;
#endif
                    if (!sent || !panther::sessionCommand(req, id)) result = 88;
                }
#endif
            }
#endif
            if (!result && req.op != 2) result = 87;
#ifdef HWL_KIT_CP2A
            if (!result && !run.Close(id)) result = 89;
#endif
#elif defined(HWL_CONFIGURE)
            if (!result) result = configure(hal, session, id);
#endif
            if (session) {
                destroy_session(session);
#if defined(HWL_FRAME) || defined(HWL_PREVIEW)
                void *plugin = dlopen("/vendor/panther/hwl-allocator.so", RTLD_NOW | RTLD_NOLOAD);
                auto finish = plugin ? reinterpret_cast<int (*)()>(dlsym(plugin, "camera_finish_checked")) : nullptr;
                const int finished = finish ? finish() : 74;
                if (!result) result = finished;
                if (plugin) dlclose(plugin);
#endif
                std::fprintf(stderr, "hwl session released id=%u\n", id);
            }
        }
#endif
        destroy_device(device);
        std::fprintf(stderr, "hwl device released id=%u result=%d\n", id, result);
        if (result) return result;
#ifdef HWL_BRIDGE
        if (!panther::sendPacket({panther::magic, 2, id, 1})) return 84;
#ifdef HWL_KIT_CP2A
        if (run.Complete()) break;
#else
        closedOnce = true;
#endif
#endif
    }
    return 0;
}
