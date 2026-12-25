#pragma once
#include "frame.h"
#include <cstdio>
#include "buffer_producer_sequenceable.h"
#include "native_buffer.h"
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mman.h>

namespace panther {
namespace nv12queue {
using Producer = OHOS::HDI::Camera::V1_0::BufferProducerSequenceable;
using Buffer = OHOS::sptr<OHOS::SurfaceBuffer>;

inline OHOS::GraphicPixelFormat PixelFormat(bool nv21)
{
    return nv21 ? OHOS::GRAPHIC_PIXEL_FMT_YCRCB_420_SP : OHOS::GRAPHIC_PIXEL_FMT_YCBCR_420_SP;
}

inline bool Describe(const Buffer &buffer, Layout &layout, bool nv21)
{
    if (!buffer || buffer->GetWidth() != Width || buffer->GetHeight() != Height ||
        buffer->GetFormat() != PixelFormat(nv21) ||
        (buffer->GetUsage() & OHOS::BUFFER_USAGE_PROTECTED)) return false;
    void *info = nullptr;
    auto result = buffer->GetPlanesInfo(&info);
    auto planes = static_cast<const OH_NativeBuffer_Planes *>(info);
    if (result == OHOS::GSERROR_OK && planes && planes->planeCount) {
        auto p = planes->planes;
        // GetPlanesInfo exposes vertical stride as columnStride on this system.
        if (planes->planeCount != 2 && !(planes->planeCount == 3 &&
            p[2].offset == p[1].offset + 1 && p[2].rowStride == p[1].rowStride)) return false;
        layout = {{p[0].offset, p[0].rowStride}, {p[1].offset, p[1].rowStride}};
    } else {
        // Panther's linear GBM allocator places CbCr immediately after visible Y rows.
        if (buffer->GetStride() < Width) return false;
        auto pitch = uint32_t(buffer->GetStride());
        layout = {{0, pitch}, {uint64_t(pitch) * Height, pitch}};
    }
    return layout.Valid(buffer->GetSize());
}

inline bool Sync(int fd, uint64_t flags)
{
    dma_buf_sync sync {flags};
    for (int i = 0; i < 8; ++i) {
        if (ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync) == 0) return true;
        if (errno != EINTR && errno != EAGAIN) break;
    }
    return false;
}

inline bool Transfer(const Buffer &buffer, const Layout &layout, const uint8_t *packed, bool compare,
                     bool swapChroma = false)
{
    auto addr = static_cast<uint8_t *>(buffer->GetVirAddr());
    const int fd = buffer->GetFileDescriptor(); // borrowed
    const uint64_t access = compare ? DMA_BUF_SYNC_READ : DMA_BUF_SYNC_WRITE;
    if (!addr || addr == MAP_FAILED || fd < 0 || !Sync(fd, DMA_BUF_SYNC_START | access)) return false;
    bool ok = layout.Transfer(addr, buffer->GetSize(), packed, Bytes, compare, swapChroma);
    return Sync(fd, DMA_BUF_SYNC_END | access) && ok;
}
} // namespace nv12queue

// One per stream. The stream serializes Attach, Push and Detach.
class PreviewQueue {
    OHOS::sptr<OHOS::Surface> surface_;
public:
    bool Attached() const { return surface_ != nullptr; }
    void Detach() { surface_ = nullptr; }
    bool Attach(const OHOS::sptr<nv12queue::Producer> &queue)
    {
        if (Attached() || !queue || !queue->producer_) return false;
        auto producer = queue->producer_;
        surface_ = OHOS::Surface::CreateSurfaceAsProducer(producer);
        return Attached();
    }
    bool Push(const uint8_t *data, size_t size, uint64_t stamp, bool nv21 = false)
    {
        using namespace nv12queue;
        if (!Attached() || !data || size != Bytes || !stamp || stamp > INT64_MAX) return false;
        OHOS::BufferRequestConfig request {};
        request.width = Width;
        request.height = Height;
        request.strideAlignment = 8;
        request.format = PixelFormat(nv21);
        request.usage = OHOS::BUFFER_USAGE_CPU_WRITE | OHOS::BUFFER_USAGE_CPU_READ | OHOS::BUFFER_USAGE_MEM_DMA;
        request.timeout = 100;
        Buffer buffer;
        int fence = -1;
        auto rc = surface_->RequestBuffer(buffer, fence, request);
        if (rc != OHOS::GSERROR_OK || !buffer) {
            std::fprintf(stderr, "queue request failed rc=%d\n", int(rc));
            if (fence >= 0) close(fence);
            return false;
        }
        Layout layout {};
        OHOS::BufferFlushConfig flush {};
        flush.damage = {0, 0, Width, Height};
        flush.timestamp = int64_t(stamp);
        if (!WaitAndClose(fence)) std::fprintf(stderr, "queue fence failed\n");
        else if (!Describe(buffer, layout, nv21)) std::fprintf(stderr, "queue layout failed\n");
        else if (!Transfer(buffer, layout, data, false, nv21)) std::fprintf(stderr, "queue copy failed\n");
        else if (surface_->FlushBuffer(buffer, -1, flush) == OHOS::GSERROR_OK) return true;
        else std::fprintf(stderr, "queue flush failed\n");
        surface_->CancelBuffer(buffer);
        return false;
    }
};
} // namespace panther
