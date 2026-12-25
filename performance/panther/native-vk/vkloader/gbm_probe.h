#include <stddef.h>
// Private ABI of the two hash-pinned panther VDI builds only. AllocInfo
// matches gen/drivers/interface/display/buffer/v1_0/display_buffer_type.h.
typedef struct {
    uint32_t width, height;
    uint64_t usage;
    uint32_t format, expectedSize;
} AllocInfo;
_Static_assert(sizeof(AllocInfo) == 24 && _Alignof(AllocInfo) == 8, "AllocInfo ABI");

// The vendor uses drivers/peripheral/base/buffer_handle.h. SDK 23 adds
// a key after virAddr, so an SDK-sized read would overrun this allocation.
typedef struct {
    int32_t fd, width, stride, height, size, format;
    uint64_t usage;
    void *virAddr;
    uint64_t phyAddr;
    uint32_t reserveFds, reserveInts;
} GbmHandle;
_Static_assert(sizeof(GbmHandle) == 56 && offsetof(GbmHandle, reserveFds) == 48, "vendor handle ABI");

static int (*allocate_buffer)(const AllocInfo *, GbmHandle **);
static void (*free_buffer)(GbmHandle *);
static int (*uninit_gbm)(void);
static bool control;
static void *allocator;

static int open_allocator(const char *mode)
{
    control = !strcmp(mode, "control");
    if (!control && strcmp(mode, "candidate")) return 1;
    const char *path = control ? "/vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so" : "./allocator.so";
    allocator = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!allocator) {
        printf("dlopen: %s\n", dlerror());
        return 1;
    }
#define GBM(name) dlsym(allocator, "_ZN4OHOS3HDI7DISPLAY" name)
    int (*init)(void) = GBM("20GbmGrallocInitializeEv");
    uninit_gbm = GBM("22GbmGrallocUninitializeEv");
    allocate_buffer = GBM("11GbmAllocMemEPKNS0_7Display6Buffer4V1_09AllocInfoEPP12BufferHandle");
    free_buffer = GBM("10GbmFreeMemEP12BufferHandle");
#undef GBM
    if (!init || !uninit_gbm || !allocate_buffer || !free_buffer) return 1;
    printf("allocator=%s\n", mode);
    return init();
}
