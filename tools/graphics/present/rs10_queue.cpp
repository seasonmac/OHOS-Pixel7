// Isolated producer and consumer. gate.inc is extracted verbatim from rs/video.h.
#include "metadata_helper.h"
#include <IPCKit/ipc_cparcel.h>
#include <native_image/native_image.h>
#include <native_window/external_window.h>
#include <cstdio>
#include <unistd.h>
using namespace OHOS;
using namespace HDI::Display::Graphic::Common::V1_0;
struct BufferDrawParam {
    sptr<SurfaceBuffer> buffer;
    GraphicColorGamut targetColorGamut = GRAPHIC_COLOR_GAMUT_SRGB;
};
#include "gate.inc"
#define REQUIRE(x) do { if (!(x)) { printf("failure line=%d\n", __LINE__); return 1; } } while(0)
static OH_NativeImage* image;
static int mode;
extern "C" int presentQueue(OHNativeWindow*, int);
extern "C" int sampleBuffer(int, int, int, int, int, unsigned);

extern "C" int inspectFrame(unsigned frame)
{
    OHNativeWindowBuffer* acquired = nullptr;
    int fence = -1;
    REQUIRE(!OH_NativeImage_AcquireNativeWindowBuffer(image, &acquired, &fence));
    if (fence >= 0) close(fence); // presentQueue waits for queue idle before invoking us.
    OH_NativeBuffer* b = nullptr;
    REQUIRE(!OH_NativeBuffer_FromNativeWindowBuffer(acquired, &b));
    auto parcel = OH_IPCParcel_Create();
    REQUIRE(parcel && !OH_NativeBuffer_WriteToParcel(b, parcel));
    OH_NativeBuffer* copy = nullptr;
    REQUIRE(!OH_NativeBuffer_ReadFromParcel(parcel, &copy) && copy);
    OH_IPCParcel_Destroy(parcel);
    {
        BufferDrawParam p{SurfaceBuffer::NativeBufferToSurfaceBuffer(copy)};
        REQUIRE(p.buffer);
        auto h = p.buffer->GetBufferHandle();
        REQUIRE(h && h->width == 1080 && h->height == 2292 && h->format == GRAPHIC_PIXEL_FMT_RGBA_1010102);
        CM_ColorSpaceType color = CM_COLORSPACE_NONE;
        REQUIRE(MetadataHelper::GetColorSpaceType(p.buffer, color) == GSERROR_OK);
        std::vector<uint32_t> keys;
        REQUIRE(p.buffer->ListMetadataKeys(keys) == GSERROR_OK);
        REQUIRE(color == (mode < 0 ? CM_SRGB_FULL : mode ? CM_BT2020_HLG_FULL : CM_BT2020_PQ_FULL));
        bool accept = PantherLinearSdr10(p);
        printf("mode=%d frame=%u usage=%llx pitch=%d color=%x accept=%d keys=", mode, frame,
            (unsigned long long)h->usage, h->stride, unsigned(color), accept);
        for (auto k : keys) printf("%u,", k);
        puts("");
        REQUIRE(accept == (mode == -1));
        if (accept) REQUIRE(!sampleBuffer(h->fd,h->size,h->stride,h->width,h->height,frame));
    }
    REQUIRE(!OH_NativeBuffer_Unreference(copy));
    REQUIRE(!OH_NativeImage_ReleaseNativeWindowBuffer(image, acquired, -1));
    return 0;
}

int main()
{
    setbuf(stdout,nullptr);
    for (mode = -1; mode <= 1; ++mode) {
        image = OH_ConsumerSurface_Create();
        REQUIRE(image);
        auto window = OH_NativeImage_AcquireNativeWindow(image);
        REQUIRE(window);
        REQUIRE(!OH_NativeWindow_NativeWindowHandleOpt(window, SET_BUFFER_GEOMETRY, 1080, 2292));
        REQUIRE(!presentQueue(window, mode));
        OH_NativeWindow_DestroyNativeWindow(window);
        OH_NativeImage_Destroy(&image);
    }
    puts("PASS rs10");
}
