#include <linux/dma-buf.h>
#include <poll.h>
#include <stddef.h>
#include <native_window/external_window.h>
#include <native_buffer/native_buffer.h>
#include "window_bridge.h"
// Adapter for the pinned arm64 Mali driver. A handle carries only the
// OHOS allocation fd plus its linear 32-bit layout, never a vendor allocation.
typedef PantherWindow W;
static atomic_ulong queued, fenced;
void pantherWindowQueues(uint64_t counts[2]) {
    counts[0] = queued;
    counts[1] = fenced;
}

void ANativeWindow_acquire(W *w) { atomic_fetch_add(&w->refs, 1); }
void ANativeWindow_release(W *w) { dropWindow(w); }
int ANativeWindow_getWidth(W *w) { return w->extent >> 32; }
int ANativeWindow_getHeight(W *w) { return (uint32_t)w->extent; }
int ANativeWindow_getFormat(W *w) { return w->layout.hardware; }
int ANativeWindow_setBuffersFormat(W *w, int f) { return f == w->layout.hardware ? 0 : -EINVAL; }
int ANativeWindow_setUsage(W *w, uint64_t u) {
    uint64_t usage = 0;
    if ((u & 0x4000) || OH_NativeWindow_NativeWindowHandleOpt(w->window, GET_USAGE, &usage))
        return -EINVAL;
    return OH_NativeWindow_NativeWindowHandleOpt(
        w->window, SET_USAGE, usage | NATIVEBUFFER_USAGE_HW_RENDER | NATIVEBUFFER_USAGE_HW_TEXTURE);
}
int ANativeWindow_query(W *w, int key, int *v) {

    switch (key) {
    case 0:
    case 6:
        *v = ANativeWindow_getWidth(w);
        break;
    case 1:
    case 7:
        *v = ANativeWindow_getHeight(w);
        break;
    case 2:
        *v=w->layout.hardware;
        break;
    case 3:
    case 4:
        *v = 1;
        break;
    case 5:
        *v = 0;
        break;
    case 8:
    case 9:
    case 10:
    case 12:
    case 13:
    case 14:
        *v = 0;
        break;
    default:
        return -EINVAL;
    }
    return 0;
}
int ANativeWindow_getBuffersDataSpace(W *w) { return 0; }
int ANativeWindow_setSwapInterval(W *w, int i) { return 0; }
int ANativeWindow_setBuffersTransform(W *w, int t) { return t ? -EINVAL : 0; }
int ANativeWindow_setBuffersDimensions(W *w, int x, int y) {
    return (x == ANativeWindow_getWidth(w) && y == ANativeWindow_getHeight(w)) || (!x && !y) ? 0 : -EINVAL;
}
#include <sys/stat.h>
#include <stdatomic.h>
typedef struct {
    uint32_t w, h, layers, fmt;
    uint64_t usage;
    uint32_t stride, r0;
    uint64_t r1;
} Desc;
// ANativeWindowBuffer layout through the native handle. The driver calls
// the common header reference hooks independently of the queue reference.
typedef struct Slot {
    uint32_t magic, version;
    void *reserved[4];
    void (*inc)(struct Slot *);
    void (*dec)(struct Slot *);
    int width, height, pitch, format;
    int usage32;
    uint64_t layerCount;
    void *reserved1;
    void *native;
    uint64_t usage;
    void *padding[7];
    Desc desc;
    uint64_t id;
    OHNativeWindowBuffer *buf;
    _Atomic int refs;
    _Alignas(8) uint32_t handle[13];
} Slot;
_Static_assert(offsetof(Slot, inc) == 40 && offsetof(Slot, dec) == 48, "arm64 window buffer ABI");
void AHardwareBuffer_acquire(Slot *b) { atomic_fetch_add(&b->refs, 1); }
void AHardwareBuffer_release(Slot *b) {
    if (atomic_fetch_sub(&b->refs, 1) == 1) {
        close(b->handle[3]);
        free(b);
    }
}
Slot *ANativeWindowBuffer_getHardwareBuffer(Slot *b) { return b; }
int AHardwareBuffer_getId(Slot *b, uint64_t *id) {
    *id = b->id;
    return 0;
}
void AHardwareBuffer_describe(Slot *b, Desc *d) { *d = b->desc; }
void *AHardwareBuffer_getNativeHandle(Slot *b) { return b->handle; }
// OHOS abort has no fence argument. Do not return a busy slot to the producer.
static int abortSlot(W *w, OHNativeWindowBuffer *buf, int fd) {
    if (!buf) {
        if (fd >= 0)
            close(fd);
        return 0;
    }
    if (fd >= 0) {
        struct pollfd f = {fd, POLLIN, 0};
        int rc;
        do
            rc = poll(&f, 1, 3000);
        while (rc < 0 && errno == EINTR);
        close(fd);
        if (rc <= 0 || !(f.revents & POLLIN))
            return -EIO;
    }
    return OH_NativeWindow_NativeWindowAbortBuffer(w->window, buf);
}
int ANativeWindow_cancelBuffer(W *w, Slot *b, int fd) {
    int rc = abortSlot(w, b->buf, fd);
    AHardwareBuffer_release(b);
    return rc;
}
int ANativeWindow_queueBuffer(W *w, Slot *b, int fd) {
    if (!b->buf || w->replacing)
        return ANativeWindow_cancelBuffer(w, b, fd);

    int rc = OH_NativeWindow_NativeWindowFlushBuffer(w->window, b->buf, fd, (Region){0});
    if (rc)
        PANEL_ERROR("queue",b->width,b->height,rc);
    if (!rc) {
        ++queued;
        if (fd >= 0)
            ++fenced;
    }
    AHardwareBuffer_release(b);
    return rc;
}
int ANativeWindow_dequeueBuffer(W *w, Slot **out, int *fd) {
    OHNativeWindowBuffer *buf = NULL;
    int width = 0, height = 0;
    uint64_t usage = 0;
    if (OH_NativeWindow_NativeWindowHandleOpt(w->window, GET_USAGE, &usage) || (usage & (1ULL << 11)) ||
        OH_NativeWindow_NativeWindowHandleOpt(w->window, GET_BUFFER_GEOMETRY, &height, &width))
        return -EINVAL;
    uint64_t extent = w->extent;
    OHNativeWindowBuffer *temporary = NULL;
    *fd = -1;
    if (windowExtent(width, height) == extent) {
        int rc = OH_NativeWindow_NativeWindowRequestBuffer(w->window, &buf, fd);
        if (rc) {
            PANEL_ERROR("dequeue",width,height,rc);
            return rc;
        }
    } else {
        // Only the resize frame needs storage for the old logical extent.
        // Use the OHOS allocator from ordinary app processes, which do not
        // have access to the system DMA heap device.
        OH_NativeBuffer_Config config = {.width = extent >> 32, .height = (uint32_t)extent,
            .format = w->layout.ohos,
            .usage = NATIVEBUFFER_USAGE_HW_RENDER | NATIVEBUFFER_USAGE_HW_TEXTURE | NATIVEBUFFER_USAGE_MEM_DMA};
        if (config.width <= 0 || config.width > 16384 || config.height <= 0 || config.height > 16384)
            return -EINVAL;
        OH_NativeBuffer *storage = OH_NativeBuffer_Alloc(&config);
        if (!storage) {
            PANEL_ERROR("temporary allocation",config.width,config.height,-ENOMEM);
            return -ENOMEM;
        }
        temporary = OH_NativeWindow_CreateNativeWindowBufferFromNativeBuffer(storage);
        OH_NativeBuffer_Unreference(storage);
        if (!temporary)
            return -ENOMEM;
    }
    BufferHandle *h = OH_NativeWindow_GetBufferHandleFromNative(buf ? buf : temporary);
    struct stat st;
    if (!h || windowExtent(h->width, h->height) != extent || h->fd < 0 ||
        h->format != w->layout.ohos || (h->usage & (1ULL << 11)) || h->width <= 0 ||
        h->height <= 0 || h->stride < 4LL * h->width || h->stride % 4 ||
        h->size < (int64_t)h->stride * h->height || fstat(h->fd, &st))
        goto fail;

    if (h->stride % 64 || st.st_size < h->size)
        goto fail;
    // ImageReceiver clients can map the same cached allocation across frames.
    // Invalidate the old CPU read mapping before giving it to Mali, after the
    // previous consumer has released the slot. GPU-only queues stay asynchronous.
    if (buf && (h->usage & (NATIVEBUFFER_USAGE_CPU_READ | NATIVEBUFFER_USAGE_CPU_READ_OFTEN))) {
        if (*fd >= 0) {
            struct pollfd fence = {*fd, POLLIN, 0};
            int ready;
            do {
                ready = poll(&fence, 1, 3000);
            } while (ready < 0 && errno == EINTR);
            if (ready <= 0 || !(fence.revents & POLLIN))
                goto fail;
        }
        struct dma_buf_sync op = {.flags = DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ};
        if (ioctl(h->fd, DMA_BUF_IOCTL_SYNC, &op))
            goto fail;
        op.flags = DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ;
        if (ioctl(h->fd, DMA_BUF_IOCTL_SYNC, &op))
            goto fail;
    }
    Slot *b = calloc(1, sizeof(*b));
    if (!b)
        goto fail;
    b->magic = 0x5f626672;
    b->version = offsetof(Slot, desc);
    b->inc = AHardwareBuffer_acquire;
    b->dec = AHardwareBuffer_release;
    b->width = h->width;
    b->height = h->height;
    b->pitch = h->stride / 4;
    b->format = w->layout.hardware;
    b->usage = b->usage32 = 0x300;
    b->layerCount = 1;
    b->native = b->handle;
    b->desc = (Desc){h->width, h->height, 1, b->format, 0x300, h->stride / 4, 0, 0};
    b->id = st.st_ino;
    b->buf = buf;
    b->refs = 1;
    uint32_t *v = b->handle;
    v[0] = 12;
    v[1] = 1;
    v[2] = 9;
    v[3] = fcntl(h->fd, F_DUPFD_CLOEXEC, 0);
    if ((int)v[3] < 0) {
        free(b);
        goto fail;
    }
    v[4] = h->width;
    v[5] = h->height;
    v[6] = h->stride;
    v[7] = h->size;
    v[8] = b->id;
    v[9] = b->id >> 32;
    v[10] = 0x300;
    v[11] = b->format;
    v[12] = w->layout.drm;
    if (temporary)
        OH_NativeWindow_DestroyNativeWindowBuffer(temporary);
    *out = b;
    return 0;
fail:
    PANEL_ERROR("layout",width,height,h ? h->stride : -1);
    if (temporary)
        OH_NativeWindow_DestroyNativeWindowBuffer(temporary);
    abortSlot(w, buf, *fd);
    *fd = -1;
    return -EINVAL;
}
// AIMapper v5 metadata encoding is little endian. A null output queries
// the precise length. Only the fixed layout below is accepted.
typedef struct {
    const char *name;
    int64_t type;
} Tag;
#define STD "android.hardware.graphics.common."
static int meta_get(const void *h, Tag key, void *dst, size_t len) {

    if (!h || !key.name || strcmp(key.name, STD "StandardMetadataType"))
        return -7;
    const uint32_t *v = h;
    if (v[0] != 12 || v[1] != 1 || v[2] != 9)
        return -7;
    uint8_t data[640];
    size_t n = 0;
#define WRITE(type, x)                                                                                     \
    do {                                                                                                   \
        type val = (x);                                                                                    \
        memcpy(data + n, &val, sizeof(val));                                                               \
        n += sizeof(val);                                                                                  \
    } while (0)
#define U(x) WRITE(uint64_t, x)
#define I(x) WRITE(uint32_t, x)
#define STR(x)                                                                                             \
    do {                                                                                                   \
        size_t size = strlen(x);                                                                           \
        U(size);                                                                                           \
        memcpy(data + n, x, size);                                                                         \
        n += size;                                                                                         \
    } while (0)
    STR(key.name);
    U(key.type);
    switch (key.type) {
    case 1:
        U(v[8] | ((uint64_t)v[9] << 32));
        break;
    case 2:
        STR("OHOS Window");
        break;
    case 3:
        U(v[4]);
        break;
    case 4:
        U(v[5]);
        break;
    case 5:
        U(1);
        break;
    case 6:
        I(v[11]);
        break;
    case 7:
        I(v[12]);
        break;
    case 8:
    case 11:
        U(0);
        break;
    case 9:
        U(v[10]);
        break;
    case 10:
        U(v[7]);
        break;
    case 12:
        STR(STD "Compression");
        U(0);
        break;
    case 13:
        STR(STD "Interlaced");
        U(0);
        break;
    case 14:
        STR(STD "ChromaSiting");
        U(0);
        break;
    case 15: {
        const bool blueFirst = v[12] == 0x34325241 || v[12] == 0x34325258;
        const unsigned channels = (v[12] & 255) == 'X' ? 3 : 4;
        U(1);
        U(channels);
        for (unsigned j = 0; j < channels; j++) {
            STR(STD "PlaneLayoutComponentType");
            U(j == 3 ? 1U << 30 : 1024U << j);
            U((blueFirst && j < 3 ? 2 - j : j) * 8);
            U(8);
        }
        U(0);
        U(32);
        U(v[6]);
        U(v[6] / 4);
        U(v[5]);
        U(v[7]);
        U(1);
        U(1);
        break;
    }
    case 16:
        U(1);
        I(0);
        I(0);
        I(v[4]);
        I(v[5]);
        break;
    case 17:
    case 18:
        I(0);
        break;
    case 19:
    case 20:
    case 21:
        return 0;
    default:
        return -7;
    }
#undef WRITE
#undef STR
#undef U
#undef I
    if (dst && len >= n)
        memcpy(dst, data, n);
    return n;
}
static int standard_get(const void *h, int64_t key, void *dst, size_t len) {
    return meta_get(h, (Tag){"android.hardware.graphics.common.StandardMetadataType", key}, dst, len);
}
static int unavailable(void) { return 7; }
int AIMapper_loadIMapper(void **out) {
    // v5 version word followed by the 15 operation pointers in ABI order.
    static _Alignas(16) void *table[] = {(void *)5,   unavailable,  unavailable, unavailable,
                                         unavailable, unavailable,  unavailable, unavailable,
                                         meta_get,    standard_get, unavailable, unavailable,
                                         unavailable, unavailable,  unavailable, unavailable};
    *out = table;
    return 0;
}
