// Exercise the native allocator separately from the panther Vulkan ICD.
#include <stdbool.h>
#include <native_buffer/native_buffer.h>
#include <stdio.h>

static int probe(int fmt, int bytes)
{
    // Match usage() in performance/panther/native-vk/vkloader/native.h.
    OH_NativeBuffer_Config cfg = {.width = 1080, .height = 2292, .format = fmt, .usage = 0x308};
    OH_NativeBuffer *buffer = OH_NativeBuffer_Alloc(&cfg);
    if (!buffer) {
        printf("fmt=%d allocation_failed\n", fmt);
        return 1;
    }
    OH_NativeBuffer_Config got = {0};
    OH_NativeBuffer_GetConfig(buffer, &got);
    int rc = OH_NativeBuffer_Unreference(buffer);
    printf("fmt=%d returned=%d size=%dx%d pitch=%d release=%d\n",
        fmt, got.format, got.width, got.height, got.stride, rc);
    return rc || got.format != fmt || got.width != cfg.width || got.height != cfg.height ||
        got.stride < bytes * cfg.width || got.stride % 64;
}

int main(void)
{
    setbuf(stdout, NULL);
    int failed = probe(NATIVEBUFFER_PIXEL_FMT_RGBA_8888, 4);
    failed |= probe(NATIVEBUFFER_PIXEL_FMT_RGB_565, 2);
    failed |= probe(NATIVEBUFFER_PIXEL_FMT_RGBA_1010102, 4);
    return failed;
}
