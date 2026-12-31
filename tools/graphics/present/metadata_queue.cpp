// Exercise the public OHOS 23 buffer queue and serialization APIs without a display.
#include <IPCKit/ipc_cparcel.h>
#include <native_buffer/native_buffer.h>
#include <native_image/native_image.h>
#include <native_window/external_window.h>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <unistd.h>

#define CHECK(expr) do { if (!(expr)) { printf("failed line %d: %s\n", __LINE__, #expr); return 1; } } while (0)
#define OK(expr) do { int rc = (expr); if (rc) { printf("line %d rc=%d\n", __LINE__, rc); return 1; } } while (0)

#include "hdr_payload.h"

static int inspect(OH_NativeBuffer* b, const char* phase, bool hlg, bool missing, bool oldSwapchain = false)
{
    OH_NativeBuffer_Config cfg {};
    OH_NativeBuffer_GetConfig(b, &cfg);
    CHECK(cfg.format == NATIVEBUFFER_PIXEL_FMT_RGBA_1010102 && cfg.width == 1080 && cfg.height == 2292);
    OH_NativeBuffer_ColorSpace space = OH_COLORSPACE_NONE;
    int color = OH_NativeBuffer_GetColorSpace(b, &space);
    int32_t n = 0;
    int type = -1;
    uint8_t* data = nullptr;
    int kind = OH_NativeBuffer_GetMetadataValue(b, OH_HDR_METADATA_TYPE, &n, &data);
    if (!kind && data && n == sizeof(type)) memcpy(&type, data, sizeof(type));
    delete[] data;
    data = nullptr;
    n = 0;
    int meta = OH_NativeBuffer_GetMetadataValue(b, OH_HDR_STATIC_METADATA, &n, &data);
    bool equal = !meta && n == sizeof(payload) && data && !memcmp(data, &payload, n);
    delete[] data;
    printf("%s hlg=%d rc=%d/%d/%d space=%d type=%d bytes=%d equal=%d\n",
        phase, hlg, color, kind, meta, space, type, n, equal);
    if (missing) {
        CHECK(color == 50002000 && kind == 50002000 && meta == 50002000);
    } else {
        CHECK(!color && !kind && equal);
        CHECK(hlg ? (space == OH_COLORSPACE_BT2020_HLG_FULL || space == OH_COLORSPACE_DISPLAY_BT2020_HLG)
                  : (space == OH_COLORSPACE_BT2020_PQ_FULL || space == OH_COLORSPACE_DISPLAY_BT2020_PQ));
        CHECK(type == (hlg && !oldSwapchain ? OH_VIDEO_HDR_HLG : OH_VIDEO_HDR_HDR10));
    }
    return 0;
}

static OH_NativeImage* image;
static bool useHlg;
static bool useCandidate;
extern "C" int presentQueue(OHNativeWindow*, int);

extern "C" int inspectFrame(unsigned frame)
{
    if (!frame) {
        FILE* maps = fopen("/proc/self/maps", "r");
        CHECK(maps);
        bool loaded = false;
        char line[512];
        while (fgets(line, sizeof(line), maps)) {
            if (!strstr(line, "/libvulkan_swapchain.so")) continue;
            CHECK(useCandidate == (strstr(line, "/data/local/tmp/") != nullptr));
            loaded = true;
        }
        fclose(maps);
        CHECK(loaded);
    }
    OHNativeWindowBuffer* acquired = nullptr;
    int fence = -1;
    OK(OH_NativeImage_AcquireNativeWindowBuffer(image, &acquired, &fence));
    if (fence >= 0) close(fence); // Vulkan queue and submission fence already waited.
    OH_NativeBuffer* b = nullptr;
    OK(OH_NativeBuffer_FromNativeWindowBuffer(acquired, &b));
    printf("frame=%u ", frame);
    CHECK(!inspect(b, "vk", useHlg, false, !useCandidate));
    auto parcel = OH_IPCParcel_Create();
    CHECK(parcel);
    OK(OH_NativeBuffer_WriteToParcel(b, parcel));
    OH_NativeBuffer* copy = nullptr;
    OK(OH_NativeBuffer_ReadFromParcel(parcel, &copy));
    OH_IPCParcel_Destroy(parcel);
    OK(OH_NativeImage_ReleaseNativeWindowBuffer(image, acquired, -1));
    CHECK(copy && !inspect(copy, "vkparcel", useHlg, !useCandidate));
    OK(OH_NativeBuffer_Unreference(copy));
    return 0;
}

static int run(bool hlg, bool candidate)
{
    image = OH_ConsumerSurface_Create();
    CHECK(image);
    auto window = OH_NativeImage_AcquireNativeWindow(image);
    CHECK(window);
    OK(OH_NativeWindow_NativeWindowHandleOpt(window, SET_BUFFER_GEOMETRY, 1080, 2292));
    OK(OH_NativeWindow_NativeWindowHandleOpt(window, SET_FORMAT, NATIVEBUFFER_PIXEL_FMT_RGBA_1010102));
    OK(OH_NativeWindow_NativeWindowHandleOpt(window, SET_USAGE, uint64_t(0x308)));
    auto space = hlg ? OH_COLORSPACE_BT2020_HLG_FULL : OH_COLORSPACE_BT2020_PQ_FULL;
    OK(OH_NativeWindow_SetColorSpace(window, space));
    OHNativeWindowBuffer* requested = nullptr;
    int fence = -1;
    OK(OH_NativeWindow_NativeWindowRequestBuffer(window, &requested, &fence));
    CHECK(fence == -1);
    OH_NativeBuffer* b = nullptr;
    OK(OH_NativeBuffer_FromNativeWindowBuffer(requested, &b));
    auto type = hlg ? OH_VIDEO_HDR_HLG : OH_VIDEO_HDR_HDR10;
    auto value = payload;
    OK(OH_NativeBuffer_SetMetadataValue(b, OH_HDR_METADATA_TYPE, sizeof(type), reinterpret_cast<uint8_t*>(&type)));
    OK(OH_NativeBuffer_SetMetadataValue(b, OH_HDR_STATIC_METADATA, sizeof(value), reinterpret_cast<uint8_t*>(&value)));
    CHECK(!inspect(b, "request", hlg, false));
    OK(OH_NativeWindow_NativeWindowFlushBuffer(window, requested, -1, Region{}));
    OHNativeWindowBuffer* acquired = nullptr;
    OK(OH_NativeImage_AcquireNativeWindowBuffer(image, &acquired, &fence));
    CHECK(fence == -1);
    OK(OH_NativeBuffer_FromNativeWindowBuffer(acquired, &b));
    CHECK(!inspect(b, "acquire", hlg, false));
    auto parcel = OH_IPCParcel_Create();
    CHECK(parcel);
    OK(OH_NativeBuffer_WriteToParcel(b, parcel));
    OH_NativeBuffer* copy = nullptr;
    OK(OH_NativeBuffer_ReadFromParcel(parcel, &copy));
    OH_IPCParcel_Destroy(parcel);
    OK(OH_NativeImage_ReleaseNativeWindowBuffer(image, acquired, -1));
    OH_NativeWindow_DestroyNativeWindow(window);
    OH_NativeImage_Destroy(&image);
    CHECK(copy && !inspect(copy, "parcel", hlg, !candidate));
    OK(OH_NativeBuffer_Unreference(copy));
    return 0;
}

static int vulkan(bool hlg, bool candidate)
{
    useHlg = hlg;
    useCandidate = candidate;
    image = OH_ConsumerSurface_Create();
    CHECK(image);
    auto window = OH_NativeImage_AcquireNativeWindow(image);
    CHECK(window);
    OK(OH_NativeWindow_NativeWindowHandleOpt(window, SET_BUFFER_GEOMETRY, 1080, 2292));
    OK(presentQueue(window, hlg));
    OH_NativeWindow_DestroyNativeWindow(window);
    OH_NativeImage_Destroy(&image);
    return 0;
}

int main(int argc, char** argv)
{
    CHECK(argc == 2);
    bool candidate = !strcmp(argv[1], "candidate");
    Dl_info info {};
    CHECK(dladdr(reinterpret_cast<void*>(OH_NativeBuffer_GetColorSpace), &info) && info.dli_fname);
    printf("surface=%s\n", info.dli_fname);
    CHECK(candidate == (strstr(info.dli_fname, "/data/local/tmp/") != nullptr));
    CHECK(!run(false, candidate));
    CHECK(!run(true, candidate));
    CHECK(!vulkan(false, candidate));
    CHECK(!vulkan(true, candidate));
    puts("queue done");
}
