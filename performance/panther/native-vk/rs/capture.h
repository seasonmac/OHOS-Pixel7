#pragma once
#include "include/core/SkSurface.h"
#include "include/gpu/ganesh/SkSurfaceGanesh.h"
#include "skia_adapter/skia_surface.h"
#include "metrics.h"
#include "include/core/SkCanvas.h"
#include "surface_buffer.h"
#include "sync_fence.h"
#include <dlfcn.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <cerrno>
#include <cstring>
#include <mutex>
namespace OHOS::Rosen {
namespace Drawing {
struct PantherSurface {
    static void Attach(Surface& target,const sk_sp<SkSurface>& sk)
    {
        target.GetImpl<SkiaSurface>()->SetSkSurface(sk);
    }
    static sk_sp<SkSurface> Get(Surface& target)
    {
        return target.GetImpl<SkiaSurface>()->GetSkSurface();
    }
};
}
extern thread_local GrRecordingContext* nativeDrawing;
// The driver owns its Ganesh context for the life of the RS render thread.
// Only reuse it on that same thread, never on a background capture worker.
extern thread_local GrRecordingContext* screenContext;
struct PantherCapture {
    GrRecordingContext* previous = nativeDrawing;
    sk_sp<SkSurface> target;
    using Submit=int(*)(int*);
    Submit submit=nullptr;
    sptr<SurfaceBuffer> buffer;

    // Only cache a completed small SDR allocation. The Ganesh wrapper and
    // canvas state are rebuilt on the render thread for each request.
    inline static std::mutex cacheMutex;
    inline static sptr<SurfaceBuffer> spare;
    static sptr<SurfaceBuffer> Take(int width,int height)
    {
        std::lock_guard<std::mutex> guard(cacheMutex);
        if (!spare || spare->GetWidth()!=width || spare->GetHeight()!=height) return nullptr;
        auto buffer=spare;
        spare=nullptr;
        return buffer;
    }
    static void Recycle(const sptr<SurfaceBuffer>& buffer)
    {
        if (buffer->GetSize()>4U*1024U*1024U) return;
        sptr<SurfaceBuffer> old;
        {
            std::lock_guard<std::mutex> guard(cacheMutex);
            old=spare;
            spare=buffer;
        }
    }

    void PrepareBuffer(const SkImageInfo& info)
    {
        RS_TRACE_NAME("PantherVK capture allocation");
        using Begin=int(*)(int,unsigned,unsigned,const SkImageInfo*,sk_sp<SkSurface>*);
        static auto lib=dlopen("/system/lib64/libpanther_vk.so",RTLD_NOW|RTLD_LOCAL);
        static auto begin=lib?reinterpret_cast<Begin>(dlsym(lib,"pantherCapture")):nullptr;
        static auto end=lib?reinterpret_cast<Submit>(dlsym(lib,"pantherSubmit")):nullptr;
        if (!begin || !end || info.width()>8192 || info.height()>8192) return;
        auto out=Take(info.width(),info.height());
        BufferRequestConfig config{};
        config.width=info.width();
        config.height=info.height();
        config.strideAlignment=8;
        config.format=GRAPHIC_PIXEL_FMT_RGBA_8888;
        config.usage=BUFFER_USAGE_CPU_READ | BUFFER_USAGE_HW_RENDER | BUFFER_USAGE_HW_TEXTURE |
            BUFFER_USAGE_MEM_DMA | BUFFER_USAGE_MEM_MMZ_CACHE;
        if (out) {
            RS_TRACE_NAME("PantherVK capture reuse");
        } else {
            out=SurfaceBuffer::Create();
            if (!out || out->Alloc(config)!=GSERROR_OK) return;
        }
        auto h=out->GetBufferHandle();
        if (!h || h->fd<0 || h->size<=0 || h->stride<4*config.width ||
            h->size<int64_t(h->stride)*config.height || h->format!=config.format ||
            h->width<config.width || h->height<config.height || (h->usage&BUFFER_USAGE_PROTECTED)) return;
        sk_sp<SkSurface> gpu;
        int rc=begin(h->fd,h->size,h->stride,&info,&gpu);
        RS_TRACE_NAME_FMT("PantherVK capture import rc=%d pitch=%d",rc,h->stride);
        if (rc || !gpu) return;
        gpu->getCanvas()->clear(SK_ColorTRANSPARENT);
        target=std::move(gpu);
        buffer=out;
        submit=end;
    }

    static bool Sync(int fd,uint64_t flags)
    {
        dma_buf_sync op{flags};
        int rc;
        do { rc=ioctl(fd,DMA_BUF_IOCTL_SYNC,&op); } while (rc<0 && errno==EINTR);
        return rc==0;
    }

    static bool Read(const sptr<SurfaceBuffer>& src,const sptr<SyncFence>& fence,Media::PixelMap& map)
    {
        {
            RS_TRACE_NAME("PantherVK capture fence wait");
            if (fence && fence->IsValid() && fence->Wait(3000)!=0) return false;
        }
        RS_TRACE_NAME_FMT("PantherVK capture readback %dx%d",map.GetWidth(),map.GetHeight());
        auto h=src->GetBufferHandle();
        int width=map.GetWidth(), height=map.GetHeight(), stride=map.GetRowStride();
        auto dst=const_cast<uint8_t*>(map.GetPixels());
        if (!h || !dst || width<=0 || width>8192 || height<=0 || height>8192 ||
            stride<width*4 || h->stride<width*4 || h->size<int64_t(h->stride)*height ||
            int64_t(stride)*(height-1)+width*4>map.GetAllocationByteCount()) return false;
        auto pixels=static_cast<const uint8_t*>(src->GetVirAddr());
        if (!pixels || !Sync(h->fd,DMA_BUF_SYNC_START|DMA_BUF_SYNC_READ)) return false;
        for (int y=0;y<height;++y) {
            std::memcpy(dst+size_t(y)*stride,pixels+size_t(y)*h->stride,size_t(width)*4);
        }
        if (!Sync(h->fd,DMA_BUF_SYNC_END|DMA_BUF_SYNC_READ)) return false;
        Recycle(src);
        return true;
    }

    void Prepare(std::shared_ptr<Drawing::Surface>& surface,bool async)
    {
        if (!surface || !screenContext || previous) return;
        auto raster = Drawing::PantherSurface::Get(*surface);
        if (!raster || raster->recordingContext()) return;
        const auto& info = raster->imageInfo();
        if (info.colorType()!=kRGBA_8888_SkColorType || info.width()<=0 || info.height()<=0) return;
        if (async) PrepareBuffer(info);
        if (!target) target=SkSurfaces::RenderTarget(screenContext,skgpu::Budgeted::kNo,info,
            1,kTopLeft_GrSurfaceOrigin,nullptr);
        if (!target) return;
        auto gpu=std::make_shared<Drawing::Surface>();
        Drawing::PantherSurface::Attach(*gpu,target);
        surface=gpu;
        nativeDrawing=screenContext;
    }
    bool Copy(Media::PixelMap& map)
    {
        if (!target) { ++pantherMetrics.captureFallback; return true; }
        RS_TRACE_NAME_FMT("PantherVK capture readback %dx%d",map.GetWidth(),map.GetHeight());
        auto dst=const_cast<uint8_t*>(map.GetPixels());
        if (!dst || map.GetRowBytes()<=0 ||
            !target->readPixels(target->imageInfo(),dst,map.GetRowBytes(),0,0)) {
            ++pantherMetrics.captureFailed;
            return false;
        }
        ++pantherMetrics.captures;
        return true;
    }
    ~PantherCapture() { nativeDrawing=previous; }
};
}
