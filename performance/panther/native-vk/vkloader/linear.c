// Isolated Mali test. Use only DMA-BUFs allocated by this process.
#include <stdbool.h>
#include "icd.c"
#include <drm/drm.h>

#define OK(call) do { int r_ = (call); if (r_) { printf("line=%d error=%d\n", __LINE__, r_); return 1; } } while (0)
#define S(t) .sType = VK_STRUCTURE_TYPE_##t

#ifdef DRAW_GRADIENT
#include "gradient.h"
#endif

#ifdef GBM_PROBE
#include "gbm_probe.h"
#endif

static int run(VkDevice d, VkQueue q, int card, int width, VkFormat format, int native, int bytes, const uint32_t rgb[3])
{
    const int height = 2292;
    int pitch = (width * bytes + 63) & ~63;
    uint64_t flags;
    VkImageUsageFlags uses = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    printf("format=%u native=%d pitch=%d\n", format, native, pitch);
    OK(usage(d, format, uses, &flags));
#ifdef GBM_PROBE
    (void)card;
    AllocInfo info = {width, height, flags, native, 0};
    GbmHandle *owner = NULL;
    int result = allocate_buffer(&info, &owner);
    printf("gbm format=%u result=%d handle=%d\n", format, result, owner != NULL);
    if (control && format != VK_FORMAT_R8G8B8A8_UNORM)
        return result == -2 && !owner ? 0 : 2;
    if (result || !owner) return 2;
    // Mutate a copy for the negative import cases. Keep the owner intact for FreeMem.
    BufferHandle b = {.fd = owner->fd, .width = owner->width, .stride = owner->stride,
        .height = owner->height, .size = owner->size, .format = owner->format,
        .usage = owner->usage, .reserveFds = owner->reserveFds, .reserveInts = owner->reserveInts};
    int size = b.size;
    printf("gbm width=%d height=%d stride=%d size=%d\n", b.width, b.height, b.stride, size);
    printf("gbm native=%d usage=%llx reserved=%u/%u fd_valid=%d\n", b.format,
        (unsigned long long)b.usage, b.reserveFds, b.reserveInts, b.fd >= 0);
    if (b.fd < 0 || b.width != width || b.height != height || b.stride != pitch ||
        b.format != native || b.usage != flags || size < pitch * height ||
        b.reserveFds || b.reserveInts) return 2;
#else
    struct drm_mode_create_dumb dumb = {.width = pitch / bytes, .height = height, .bpp = bytes * 8};
    OK(ioctl(card, DRM_IOCTL_MODE_CREATE_DUMB, &dumb));
    printf("drm bpp=%u pitch=%u size=%llu\n", dumb.bpp, dumb.pitch, (unsigned long long)dumb.size);
    if (dumb.size > INT32_MAX || dumb.pitch != pitch) return 2;
    struct drm_prime_handle prime = {.handle = dumb.handle, .flags = DRM_CLOEXEC | DRM_RDWR};
    OK(ioctl(card, DRM_IOCTL_PRIME_HANDLE_TO_FD, &prime));
    struct drm_mode_destroy_dumb drop = {.handle = dumb.handle};
    OK(ioctl(card, DRM_IOCTL_MODE_DESTROY_DUMB, &drop));
    int size = dumb.size;
    BufferHandle b = {.width = width, .height = height, .fd = prime.fd, .size = size, .stride = pitch, .format = native};
    b.usage = flags;
#endif
    VkNativeBufferOHOS nb = {S(NATIVE_BUFFER_OHOS), .handle = (struct OHBufferHandle *)&b};
    VkImageCreateInfo ci = {S(IMAGE_CREATE_INFO), .pNext = &nb, .imageType = VK_IMAGE_TYPE_2D,
        .format = format, .extent = {width, height, 1}, .mipLevels = 1, .arrayLayers = 1,
        .samples = VK_SAMPLE_COUNT_1_BIT, .usage = uses};
    VkImage img;
    b.stride = pitch - 64;
    OK(image(d, &ci, NULL, &img) != VK_ERROR_INVALID_EXTERNAL_HANDLE);
    b.stride = pitch;
    b.size = pitch * height - 1;
    OK(image(d, &ci, NULL, &img) != VK_ERROR_INVALID_EXTERNAL_HANDLE);
    b.size = size;
    if (format != VK_FORMAT_R8G8B8A8_UNORM) {
        b.format = NATIVEBUFFER_PIXEL_FMT_RGBA_8888;
        OK(image(d, &ci, NULL, &img) != VK_ERROR_INVALID_EXTERNAL_HANDLE);
        b.format = native;
    }
    b.usage |= 1ULL << 11;
    OK(image(d, &ci, NULL, &img) != VK_ERROR_INVALID_EXTERNAL_HANDLE);
    b.usage = flags;
    OK(image(d, &ci, NULL, &img));
    VkCommandPoolCreateInfo pci = {S(COMMAND_POOL_CREATE_INFO), .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VkCommandPool pool;
    OK(PROC(d, CreateCommandPool)(d, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo alloc = {S(COMMAND_BUFFER_ALLOCATE_INFO), .commandPool = pool, .commandBufferCount = 1};
    VkCommandBuffer cmd;
    OK(PROC(d, AllocateCommandBuffers)(d, &alloc, &cmd));
    void *ptr = mmap(NULL, size, PROT_READ, MAP_SHARED, b.fd, 0);
    if (ptr == MAP_FAILED) return 3;
    int frames = format == VK_FORMAT_A2B10G10R10_UNORM_PACK32 ? 4 : 3;
    int total = frames;
#ifdef DRAW_GRADIENT
    Gradient gradient = {0};
    ++total;
#endif
    for (int channel = 0; channel < total; channel++) {
        VkCommandBufferBeginInfo begin = {S(COMMAND_BUFFER_BEGIN_INFO)};
        OK(PROC(d, BeginCommandBuffer)(cmd, &begin));
        VkImageMemoryBarrier barrier = {S(IMAGE_MEMORY_BARRIER), .image = img,
            .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
            .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1},
            .newLayout = VK_IMAGE_LAYOUT_GENERAL, .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT};
        uint32_t expected = 0;
        VkPipelineStageFlags stage = VK_PIPELINE_STAGE_TRANSFER_BIT;
#ifdef DRAW_GRADIENT
        if (channel == frames) {
            OK(draw_gradient(d, cmd, img, format, (VkExtent2D){width, height}, &gradient));
            stage = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
            barrier.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        } else
#endif
        {
            PROC(d, CmdPipelineBarrier)(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                0, 0, NULL, 0, NULL, 1, &barrier);
            VkClearColorValue color = {.float32 = {0, 0, 0, 1}};
            if (channel == 3) {
                color = (VkClearColorValue){.float32 = {1.0f/1023, 513.0f/1023, 1022.0f/1023, 2.0f/3}};
                expected = 1u | (513u << 10) | (1022u << 20) | (2u << 30);
            } else {
                color.float32[channel] = 1;
                expected = rgb[channel];
            }
            PROC(d, CmdClearColorImage)(cmd, img, VK_IMAGE_LAYOUT_GENERAL, &color, 1, &barrier.subresourceRange);
            barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        }
        barrier.oldLayout = VK_IMAGE_LAYOUT_GENERAL;
        barrier.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        PROC(d, CmdPipelineBarrier)(cmd, stage, VK_PIPELINE_STAGE_HOST_BIT,
            0, 0, NULL, 0, NULL, 1, &barrier);
        OK(PROC(d, EndCommandBuffer)(cmd));
        VkSubmitInfo submit = {S(SUBMIT_INFO), .commandBufferCount = 1, .pCommandBuffers = &cmd};
        OK(realQueueSubmit(q, 1, &submit, VK_NULL_HANDLE));
        OK(realQueueWaitIdle(q));
        struct dma_buf_sync sync = {.flags = DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ};
        OK(ioctl(b.fd, DMA_BUF_IOCTL_SYNC, &sync));
        unsigned bad = 0;
        for (int y = 0; y < height; y++) {
            const uint8_t *row = (const uint8_t *)ptr + y * pitch;
            for (int x = 0; x < width; x++) {
                uint32_t value = 0;
                memcpy(&value, row + x * bytes, bytes);
#ifdef DRAW_GRADIENT
                if (channel == frames) expected = packed_pixel(format, x, y);
#endif
                if (value != expected) {
                    if (!bad) printf("first mismatch x=%d y=%d value=%x expected=%x\n", x, y, value, expected);
                    bad++;
                }
            }
        }
        sync.flags = DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ;
        OK(ioctl(b.fd, DMA_BUF_IOCTL_SYNC, &sync));
        if (channel == frames)
            printf("gradient format=%u pixels=%d mismatch=%u\n", format, width * height, bad);
        else
            printf("channel=%d expected=%08x mismatch=%u\n", channel, expected, bad);
        if (bad) return 4;
    }
#ifdef DRAW_GRADIENT
    release_gradient(d, &gradient);
#endif
    PROC(d, DestroyCommandPool)(d, pool, NULL);
    destroyImage(d, img, NULL);
    OK(munmap(ptr, size));
#ifdef GBM_PROBE
    free_buffer(owner);
    if (fcntl(b.fd, F_GETFD) != -1 || errno != EBADF) return 5;
    printf("gbm released=%u\n", format);
#else
    OK(close(b.fd));
#endif
    return 0;
}

int main(int argc, char **argv)
{
    setbuf(stdout, NULL);
    alarm(30);
    pthread_once(&once, open_hal);
    if (!dev) return 1;
    VkApplicationInfo app = {S(APPLICATION_INFO), .apiVersion = VK_API_VERSION_1_1};
    VkInstanceCreateInfo info = {S(INSTANCE_CREATE_INFO), .pApplicationInfo = &app};
    VkInstance instance;
    OK(createInstance(&info, NULL, &instance));
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    OK(((PFN_vkEnumeratePhysicalDevices)dev->get(instance, "vkEnumeratePhysicalDevices"))(instance, &count, &gpu));
    if (count != 1) return 1;
    VkPhysicalDeviceProperties prop;
    ((PFN_vkGetPhysicalDeviceProperties)dev->get(instance, "vkGetPhysicalDeviceProperties"))(gpu, &prop);
    printf("gpu=%s\n", prop.deviceName);
    if (strcmp(prop.deviceName, "Mali-G710")) return 1;
    float priority = 1;
    VkDeviceQueueCreateInfo queue = {S(DEVICE_QUEUE_CREATE_INFO), .queueCount = 1, .pQueuePriorities = &priority};
    VkDeviceCreateInfo device = {S(DEVICE_CREATE_INFO), .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue};
    VkDevice d;
    OK(createDevice(gpu, &device, NULL, &d));
    VkQueue q;
    PROC(d, GetDeviceQueue)(d, 0, 0, &q);
#ifdef GBM_PROBE
    if (argc != 2) return 1;
    OK(open_allocator(argv[1]));
    int card = -1;
#else
    (void)argc;
    (void)argv;
    int card = open("/dev/dri/card0", O_RDWR | O_CLOEXEC);
    if (card < 0) return 1;
#endif
    const int widths[] = {
        1080,
#ifdef GBM_PROBE
        // Exercise both sides of the shared 1088-pixel alignment boundary.
        1087, 1088, 1089, 1080,
#endif
    };
    int rc = 0;
    for (unsigned i = 0; !rc && i < sizeof(widths) / sizeof(widths[0]); i++) {
        int w = widths[i];
        rc = run(d, q, card, w, VK_FORMAT_R8G8B8A8_UNORM, NATIVEBUFFER_PIXEL_FMT_RGBA_8888, 4,
            (uint32_t[]){0xff0000ff, 0xff00ff00, 0xffff0000});
        if (!rc) rc = run(d, q, card, w, VK_FORMAT_R5G6B5_UNORM_PACK16, NATIVEBUFFER_PIXEL_FMT_RGB_565, 2,
            (uint32_t[]){0xf800, 0x07e0, 0x001f});
        if (!rc) rc = run(d, q, card, w, VK_FORMAT_A2B10G10R10_UNORM_PACK32, NATIVEBUFFER_PIXEL_FMT_RGBA_1010102, 4,
            (uint32_t[]){0xc00003ff, 0xc00ffc00, 0xfff00000});
    }
#ifdef GBM_PROBE
    OK(uninit_gbm());
    OK(dlclose(allocator));
#else
    close(card);
#endif
    PROC(d, DestroyDevice)(d, NULL);
    ((PFN_vkDestroyInstance)dev->get(instance, "vkDestroyInstance"))(instance, NULL);
    return rc;
}
