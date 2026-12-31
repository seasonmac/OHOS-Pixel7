// Exercise only the OHOS allocator -> LWIS import contract. No sensor, power,
// register or streaming commands. Never expose buffer contents or IOVAs.
#include <stdbool.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <native_buffer/native_buffer.h>
#include <native_window/external_window.h>
#include "lwis_commands.h"

static int issue(int fd, struct lwis_cmd_pkt *req)
{
    req->ret_code = -1;
    if (ioctl(fd, LWIS_CMD_PACKET, req)) return -errno;
    return req->ret_code;
}

static int idle(int fd)
{
    struct lwis_cmd_get_device_enable_state s = {
        .header.cmd_id = LWIS_CMD_ID_GET_DEVICE_ENABLE_STATE,
        .state = DEVICE_ENABLE_STATE_INVALID
    };
    return !issue(fd, &s.header) && s.state == DEVICE_ENABLE_STATE_DISABLE;
}

static int import_one(const char *name, int buffer)
{
    char path[64];
    snprintf(path, sizeof(path), "/dev/lwis-%s", name);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) { perror(path); return 1; }
    struct lwis_cmd_device_info dev = {.header.cmd_id = LWIS_CMD_ID_GET_DEVICE_INFO};
    if (issue(fd, &dev.header) || dev.info.type != DEVICE_TYPE_IOREG ||
        strncmp(dev.info.name, name, sizeof(dev.info.name)) || !idle(fd)) {
        printf("unavailable=%s\n", name);
        close(fd);
        return 1;
    }
    struct lwis_cmd_dma_buffer_enroll add = {
        .header.cmd_id = LWIS_CMD_ID_DMA_BUFFER_ENROLL,
        .info = {.fd = buffer, .dma_write = true, .dma_read = true}
    };
    int mapped = issue(fd, &add.header);
    int removed = -1;
    if (!mapped) {
        struct lwis_cmd_dma_buffer_disenroll del = {
            .header.cmd_id = LWIS_CMD_ID_DMA_BUFFER_DISENROLL,
            .info = {.fd = buffer, .dma_vaddr = add.info.dma_vaddr}
        };
        removed = issue(fd, &del.header);
    }
    int off = idle(fd);
    int closed = close(fd);
    printf("node=%s id=%d type=%d blocks=%d clocks=%d import=%d valid=%d release=%d idle=%d close=%d\n",
        name, dev.info.id, dev.info.type, dev.info.num_regs, dev.info.num_clks,
        mapped, !!add.info.dma_vaddr, removed, off, closed);
    return mapped || !add.info.dma_vaddr || removed || !off || closed;
}

static int probe(const char *label, int format)
{
    OH_NativeBuffer_Config cfg = {.width=1280, .height=720, .format=format,
        .usage=NATIVEBUFFER_USAGE_MEM_DMA | NATIVEBUFFER_USAGE_CPU_READ | NATIVEBUFFER_USAGE_CPU_WRITE};
    OH_NativeBuffer *buffer = OH_NativeBuffer_Alloc(&cfg);
    if (!buffer) { printf("allocation_failed=%s\n",label); return 1; }
    OHNativeWindowBuffer *wrapper = OH_NativeWindow_CreateNativeWindowBufferFromNativeBuffer(buffer);
    BufferHandle *h = wrapper ? OH_NativeWindow_GetBufferHandleFromNative(wrapper) : NULL;
    int failed = 1;
    const int minimum = cfg.width * cfg.height * (format == NATIVEBUFFER_PIXEL_FMT_RGBA_8888 ? 8 : 3) / 2;
    if (h && h->fd >= 0 && h->width == cfg.width && h->height == cfg.height &&
        h->size >= minimum && h->format == cfg.format && h->stride >= cfg.width) {
        printf("format=%s width=%d height=%d stride=%d bytes=%d\n", label,h->width,h->height,h->stride,h->size);
        failed = import_one("csi", h->fd);
        failed |= import_one("g3aa", h->fd);
        failed |= import_one("itp", h->fd);
        failed |= import_one("mcsc", h->fd);
    } else {
        printf("invalid_handle=%s\n",label);
    }
    if (wrapper) OH_NativeWindow_DestroyNativeWindowBuffer(wrapper);
    int released = OH_NativeBuffer_Unreference(buffer);
    printf("format_end=%s unref=%d\n",label,released);
    return failed || released;
}

int main(void)
{
    setbuf(stdout,NULL);
    int failed = probe("NV12", NATIVEBUFFER_PIXEL_FMT_YCBCR_420_SP);
    failed |= probe("RGBA8", NATIVEBUFFER_PIXEL_FMT_RGBA_8888);
    return failed;
}
