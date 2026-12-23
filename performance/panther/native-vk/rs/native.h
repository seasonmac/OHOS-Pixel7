#include "metrics.h"
#include "engine/rs_base_render_engine.h"
#include <dlfcn.h>
#include <thread>
#include "platform/ohos/backend/rs_surface_frame_ohos_raster.h"
#include "skia_adapter/skia_surface.h"
#include "include/core/SkSurface.h"

#include "capture.h"
namespace OHOS::Rosen {
thread_local GrRecordingContext* screenContext=nullptr;
PantherMetrics pantherMetrics;
thread_local GrRecordingContext* nativeDrawing=nullptr;
struct NativeFrame {
    using Begin=int(*)(int,unsigned,unsigned,unsigned,unsigned,sk_sp<SkSurface>*);
    using End=int(*)();
    End finish=nullptr;
    using Async=int(*)(int*);
    Async submit=nullptr;
    void Bind(RSSurfaceFrame* frame,std::shared_ptr<Drawing::Surface>& surface,int width,int height)
    {
        if (nativeDrawing || frame->GetType()!=RSSurfaceFrameType::RS_SURFACE_FRAME_OHOS_RASTER) return;
        auto raster=static_cast<RSSurfaceFrameOhosRaster*>(frame);
        auto out=raster->GetBuffer();
        if (!out || (out->GetUsage() & BUFFER_USAGE_PROTECTED) || width<=0 || height<=0 ||
            width>8192 || height>8192 || out->GetWidth()<width || out->GetHeight()<height) return;
        auto h=out->GetBufferHandle();
        if (!h || h->stride<width*4 || h->size<int64_t(h->stride)*height || h->width<width || h->height<height || h->format!=GRAPHIC_PIXEL_FMT_RGBA_8888) return;
        static auto owner=std::this_thread::get_id();
        if (owner!=std::this_thread::get_id()) return;
        static auto lib=dlopen("/system/lib64/libpanther_vk.so",RTLD_NOW|RTLD_LOCAL);
        if (!lib) { static auto err=[](){const char* msg=dlerror();return std::string(msg?msg:"unknown");}(); RS_TRACE_NAME_FMT("PantherVK failed %s",err.c_str()); return; }
        static auto begin=lib?reinterpret_cast<Begin>(dlsym(lib,"pantherBeginSized")):nullptr;
        static auto end=lib?reinterpret_cast<End>(dlsym(lib,"pantherEnd")):nullptr;
        sk_sp<SkSurface> sk;
        int rc=begin && end?begin(h->fd,h->size,h->stride,width,height,&sk):-1;
        RS_TRACE_NAME_FMT("PantherVK bind rc=%d pitch=%d size=%dx%d",rc,h->stride,width,height);
        static unsigned count=0;
        if ((count++%300)==0) RS_LOGI("PantherVK begin=%{public}d pitch=%{public}d frame=%{public}u",rc,h->stride,count);
        if (rc) return;
        auto target=std::make_shared<Drawing::Surface>();
        Drawing::PantherSurface::Attach(*target,sk);
        surface=target;
        nativeDrawing=sk->recordingContext();
        screenContext=nativeDrawing;
        finish=end;
        static auto async=reinterpret_cast<Async>(dlsym(lib,"pantherSubmit"));
        submit=async;
    }
    // Transfer the same sync_file to the display and the source buffer
    // collector. RSRenderFrame::Reset suppresses its automatic second flush.
    sptr<SyncFence> Present(RSRenderFrame& frame)
    {
        if (!finish || !submit || !frame.GetSurface() || !frame.GetSurface()->GetSurface()) {
            Submit();
            frame.Flush();
            return frame.GetAcquireFence();
        }
        auto producer=frame.GetSurface()->GetSurface();
        auto raster=static_cast<RSSurfaceFrameOhosRaster*>(frame.GetFrame().get());
        int fd=-1;
        int rc;
        {
            RS_TRACE_NAME("PantherVK::Submit");
            rc=submit(&fd);
        }
        finish=nullptr;
        nativeDrawing=nullptr;
        if (rc) {
            ++pantherMetrics.lost;
            RS_LOGE("PantherVK device lost");
            producer->CancelBuffer(raster->buffer_);
            frame.Reset();
            return SyncFence::InvalidFence();
        }
        ++pantherMetrics.submitted;
        if (fd<0) {
            ++pantherMetrics.syncSubmit;
            frame.Flush();
            return frame.GetAcquireFence();
        }
        sptr<SyncFence> fence=new SyncFence(fd);
        ++pantherMetrics.fenced;
        raster->flushConfig_.timestamp=0;
        auto ret=producer->FlushBuffer(raster->buffer_,fence,raster->flushConfig_);
        RS_TRACE_NAME_FMT("PantherVK handoff fd=%d rc=%d",fd,int(ret));
        if (ret!=GSERROR_OK) {
            ++pantherMetrics.presentFailed;
            RS_LOGE("PantherVK present error %{public}d",int(ret));
            fence->Wait(-1);
            producer->CancelBuffer(raster->buffer_);
        }
        frame.Reset();
        return fence;
    }
    void Submit()
    {
        if (!finish) return;
        RS_TRACE_NAME("PantherVK::Submit");
        ++pantherMetrics.syncSubmit;
        if (finish()) { ++pantherMetrics.lost; RS_LOGE("PantherVK device lost"); } else { ++pantherMetrics.submitted; }
        nativeDrawing=nullptr;
        finish=nullptr;
    }
    ~NativeFrame(){ Submit(); }
};
}
