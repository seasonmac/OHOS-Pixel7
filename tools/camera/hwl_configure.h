// CP2A arm64. The vendor AIDL service converts at 0x2aba0, calls
// ConfigureStreams at 0x13024 and translates returned streams at 0x27990.
#pragma once
struct PixelStream {
    int32_t id, direction, width, height, format;
    uint64_t usage;
    int32_t dataspace, rotation;
    bool physical;
    uint32_t physical_id, buffer_size;
    int32_t group;
    bool maximum_resolution, default_resolution;
    int32_t dynamic_range, use_case, color_space;
    bool readout_timestamp;
};

struct PixelConfig {
    const PixelStream *begin, *end, *capacity;
    uint32_t mode;
    void *settings;
    uint32_t counter;
    bool multi_resolution;
    uint64_t log_id;
};

struct PixelHalStream {
    int32_t id, format;
    uint64_t producer, consumer;
    uint32_t max_buffers;
    int32_t dataspace;
    bool physical;
    uint32_t physical_id;
    bool managed;
    unsigned char tail[39];
};
static_assert(sizeof(PixelStream) == 80 && offsetof(PixelStream, usage) == 24 &&
              offsetof(PixelStream, group) == 52 && offsetof(PixelStream, dynamic_range) == 60);
static_assert(sizeof(PixelConfig) == 56 && offsetof(PixelConfig, counter) == 40);
static_assert(sizeof(PixelHalStream) == 80 && offsetof(PixelHalStream, max_buffers) == 24);

#ifdef HWL_PREVIEW
#include "bridge/preview.h"
struct PreviewRequest {
    unsigned partialCount = 0;
    using Capture = int (*)(void *, void *, unsigned, uint64_t, bool, unsigned, int, uint64_t *);
    Capture capture = nullptr;
    uint64_t usage = 0;
    bool managed = false;
};
#endif

static int configure(void *hal, void *session, unsigned camera, uint32_t *limit = nullptr
#ifdef HWL_PREVIEW
    , PreviewRequest *request = nullptr
#endif
)
{
    // Borrow one contiguous input range. Retain the vendor-owned response
    // until _exit instead of freeing its nested vectors via another runtime.
    struct Output {
        const PixelHalStream *begin, *end, *capacity;
    } output{};
    using Configure = int (*)(void *, const PixelConfig *, bool, Output *);
    auto apply = reinterpret_cast<Configure>(dlsym(hal,
        "_ZN7android17google_camera_hal19CameraDeviceSession16ConfigureStreamsERKNS0_19StreamConfigurationEbPNS0_22ConfigureStreamsReturnE"));
    if (!apply) return 43;
#if defined(HWL_FRAME) || defined(HWL_PREVIEW)
    void *plugin = dlopen("/vendor/panther/hwl-allocator.so", RTLD_NOW | RTLD_NOLOAD);
    if (!plugin) return 72;
    using Attach = int (*)(void *, void *);
    auto attach = reinterpret_cast<Attach>(dlsym(plugin, "camera_callbacks"));
#ifdef HWL_PREVIEW
    if (!request || !attach) return 73;
    request->capture = reinterpret_cast<PreviewRequest::Capture>(dlsym(plugin, "camera_preview"));
    if (!request->capture) return 73;
#else
    using Frame = int (*)(void *, void *, unsigned, uint64_t, bool, unsigned);
    auto frame = reinterpret_cast<Frame>(dlsym(plugin, "camera_frame"));
    if (!attach || !frame) return 73;
#endif
#ifdef HWL_KIT_STREAM
    using StreamAttach = int (*)(void *, void *, unsigned);
    auto streamAttach = reinterpret_cast<StreamAttach>(dlsym(plugin, "camera_stream_callbacks"));
    if (!streamAttach) return 73;
    int status = streamAttach(hal, session, request->partialCount);
#else
    int status = attach(hal, session);
#endif
    if (status) return status;
#endif
    PixelStream stream{};
    stream.width = 640;
    stream.height = 480;
    stream.format = 35; // YUV_420_888
    stream.usage = 3; // CPU_READ_OFTEN
    stream.dataspace = 0x08c20000; // JFIF
    stream.group = -1;
    stream.default_resolution = true;
    stream.dynamic_range = 1; // standard
    stream.color_space = -1;
    PixelConfig config{};
    config.begin = &stream;
    config.end = config.capacity = &stream + 1;
    config.counter = 1;
    std::fprintf(stderr, "hwl configure begin id=%u stream=0 format=35 size=640x480\n", camera);
    int rc = apply(session, &config, false, &output);
    bool single = output.begin && output.end == output.begin + 1 && output.capacity >= output.end;
    std::fprintf(stderr, "hwl configure id=%u rc=%d single=%d\n", camera, rc, single);
    if (rc || !single) return 44;
    const auto &s = *output.begin;
    std::fprintf(stderr, "hwl configured id=%u stream=%d format=%d max=%u producer=%llu consumer=%llu\n",
                 camera, s.id, s.format, s.max_buffers, static_cast<unsigned long long>(s.producer),
                 static_cast<unsigned long long>(s.consumer));
    if (s.id != stream.id || !s.max_buffers || s.format != stream.format) return 45;
    if (limit) *limit = s.max_buffers;
#ifdef HWL_PREVIEW
    request->usage = s.producer | s.consumer | stream.usage;
    request->managed = s.managed;
#endif
#ifdef HWL_FRAME
    return frame(hal, session, camera, s.producer | s.consumer | stream.usage, s.managed, s.max_buffers);
#else
    return 0;
#endif
}
