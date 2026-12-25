#include <dlfcn.h>
#include "metrics.h"
#include "include/core/SkYUVAPixmaps.h"
#include "include/gpu/ganesh/SkImageGanesh.h"
#include "skia_adapter/skia_image.h"
namespace OHOS::Rosen {
extern thread_local GrRecordingContext* nativeDrawing;
namespace {
// Require the linear panther allocation and the shared metadata page from 0079.
// A missing color declaration, HDR payload or another output gamut needs DrawBuffer.
bool PantherLinearSdr10(const BufferDrawParam& params)
{
    const auto& buf = params.buffer;
    const auto h = buf->GetBufferHandle();
    if (!h || h->format != GRAPHIC_PIXEL_FMT_RGBA_1010102 || h->reserveFds != 1 ||
        h->reserveInts != 1 || h->reserve[1] != 0x504d4401 || h->reserve[0] < 0 ||
        (h->usage & BUFFER_USAGE_PROTECTED) || !(h->usage & BUFFER_USAGE_HW_RENDER) ||
        h->width <= 0 || h->width > 8192 || h->height <= 0 || h->height > 8192 ||
        h->stride != ((h->width + 15) & ~15) * 4 || h->size < h->stride * h->height ||
        params.targetColorGamut != GraphicColorGamut::GRAPHIC_COLOR_GAMUT_SRGB) {
        return false;
    }
    using namespace HDI::Display::Graphic::Common::V1_0;
    CM_ColorSpaceType space = CM_COLORSPACE_NONE;
    if (MetadataHelper::GetColorSpaceType(buf, space) != GSERROR_OK || space != CM_SRGB_FULL) {
        return false;
    }
    std::vector<uint32_t> keys;
    if (buf->ListMetadataKeys(keys) != GSERROR_OK) return false;
    for (auto key : keys) {
        if (key >= ATTRKEY_HDR_METADATA_TYPE && key <= ATTRKEY_HDR_PROCESSED) return false;
    }
    return true;
}

// The caller has waited for the producer fence. RS holds the source until
// the frame completion fence signals or a synchronous readback finishes.
bool DrawPantherTexture(RSPaintFilterCanvas& canvas,BufferDrawParam& params)
{
    const auto& buf=params.buffer;
    if (!nativeDrawing || !buf || (buf->GetUsage() & BUFFER_USAGE_PROTECTED) || !canvas.GetGPUContext()) return false;
    const auto fmt=buf->GetFormat();
    const bool bgra=fmt==GRAPHIC_PIXEL_FMT_BGRA_8888 || fmt==GRAPHIC_PIXEL_FMT_BGRX_8888;
    const bool tenBit=fmt==GRAPHIC_PIXEL_FMT_RGBA_1010102;
    if (!tenBit && !bgra && fmt!=GRAPHIC_PIXEL_FMT_RGBA_8888 && fmt!=GRAPHIC_PIXEL_FMT_RGBX_8888) return false;
    const bool opaque=params.ignoreAlpha || fmt==GRAPHIC_PIXEL_FMT_RGBX_8888 || fmt==GRAPHIC_PIXEL_FMT_BGRX_8888;
    auto h=buf->GetBufferHandle();
    if (!h || h->fd<0 || h->size<=0 || h->stride<=0 || h->width<=0 || h->height<=0) return false;
    using Sample=int(*)(int,unsigned,unsigned,unsigned,unsigned,bool,bool,sk_sp<SkImage>*);
    static auto lib=dlopen("/system/lib64/libpanther_vk.so",RTLD_NOW|RTLD_LOCAL);
    static auto sample=lib?reinterpret_cast<Sample>(dlsym(lib,"pantherSample")):nullptr;
    sk_sp<SkImage> sk;
    int rc;
    if (tenBit) {
        using Sample10=int(*)(int,unsigned,unsigned,unsigned,unsigned,bool,sk_sp<SkImage>*);
        static auto sample10=lib?reinterpret_cast<Sample10>(dlsym(lib,"pantherSample1010102")):nullptr;
        if (!sample10 || !PantherLinearSdr10(params)) return false;
        rc=sample10(h->fd,h->size,h->stride,h->width,h->height,opaque,&sk);
    } else {
        if (!sample) return false;
        rc=sample(h->fd,h->size,h->stride,h->width,h->height,bgra,opaque,&sk);
    }
    RS_TRACE_NAME_FMT("PantherVK texture rc=%d %dx%d pitch=%d fmt=%d",rc,h->width,h->height,h->stride,int(fmt));
    if (rc || !sk) return false;
    Drawing::Image image;
    auto impl=image.GetImpl<Drawing::SkiaImage>();
    if (!impl) return false;
    impl->SetSkImage(sk);
    ++pantherMetrics.textures;
    canvas.DrawImageRect(image,params.srcRect,params.dstRect,Drawing::SamplingOptions(),
        Drawing::SrcRectConstraint::STRICT_SRC_RECT_CONSTRAINT);
    return true;
}
bool DrawPantherVideo(RSPaintFilterCanvas& canvas,BufferDrawParam& params)
{
    const auto& buf=params.buffer;
    if (!nativeDrawing || !canvas.GetGPUContext() || !buf || (buf->GetUsage()&BUFFER_USAGE_PROTECTED)) return false;
    const int w=buf->GetWidth(), h=buf->GetHeight(), pitch=buf->GetStride();
    if (w<=0 || h<=0 || w>4096 || h>4096 || ((w|h)&1) || pitch<w || pitch>8192 ||
        size_t(pitch)*h*3/2>buf->GetSize()) return false;
    const bool vu=buf->GetFormat()==GRAPHIC_PIXEL_FMT_YCRCB_420_SP;
    using Video=int(*)(int,unsigned,unsigned,unsigned,unsigned,bool,sk_sp<SkImage>*);
    static auto lib=dlopen("/system/lib64/libpanther_vk.so",RTLD_NOW|RTLD_LOCAL);
    static auto video=lib?reinterpret_cast<Video>(dlsym(lib,"pantherVideo")):nullptr;
    sk_sp<SkImage> sk;
    auto handle=buf->GetBufferHandle();
    int rc=video && handle && handle->fd>=0 && handle->size>0 ?
        video(handle->fd,handle->size,pitch,w,h,vu,&sk) : -1;
    RS_TRACE_NAME_FMT("PantherVK planes rc=%d %dx%d pitch=%d vu=%d",rc,w,h,pitch,int(vu));
    if (!rc && sk) {
        ++pantherMetrics.videoImports;
    } else {
        ++pantherMetrics.videoUploads;
        auto src=static_cast<const uint8_t*>(buf->GetVirAddr());
        if (!src) return false;
        using Plane=SkYUVAInfo::PlaneConfig;
        SkYUVAInfo info({w,h},vu?Plane::kY_VU:Plane::kY_UV,SkYUVAInfo::Subsampling::k420,kJPEG_Full_SkYUVColorSpace);
        SkPixmap planes[SkYUVAInfo::kMaxPlanes];
        planes[0].reset(SkImageInfo::Make(w,h,kGray_8_SkColorType,kOpaque_SkAlphaType),src,pitch);
        planes[1].reset(SkImageInfo::Make(w/2,h/2,kR8G8_unorm_SkColorType,kOpaque_SkAlphaType),src+size_t(pitch)*h,pitch);
        auto pixmaps=SkYUVAPixmaps::FromExternalPixmaps(info,planes);
        if (!pixmaps.isValid()) return false;
        sk=SkImages::TextureFromYUVAPixmaps(nativeDrawing,pixmaps);
    }
    if (!sk) return false;
    Drawing::Image image;
    auto impl=image.GetImpl<Drawing::SkiaImage>();
    if (!impl) return false;
    impl->SetSkImage(sk);
    ++pantherMetrics.yuv;
    RS_TRACE_NAME_FMT("PantherVK YUV %dx%d vu=%d",w,h,int(vu));
    canvas.DrawImageRect(image,params.srcRect,params.dstRect,Drawing::SamplingOptions(),
        Drawing::SrcRectConstraint::STRICT_SRC_RECT_CONSTRAINT);
    return true;
}
}
}
