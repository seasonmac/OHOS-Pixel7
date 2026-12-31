// Isolated linear01 probe. Use the 56-byte product ABI, not the public SDK handle.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <cstdint>
#include <cstddef>
struct BufferHandle {
    int32_t fd, width, stride, height, size, format;
    uint64_t usage;
    void* virAddr;
    uint64_t phyAddr;
    uint32_t reserveFds, reserveInts;
    int32_t reserve[0];
};
static_assert(sizeof(BufferHandle) == 56 && offsetof(BufferHandle, reserve) == 56);
struct Info {
    uint32_t width, height;
    uint64_t usage;
    uint32_t format, expectedSize;
};
static BufferHandle* (*AllocateBufferHandle)(uint32_t, uint32_t);
static int (*FreeBufferHandle)(BufferHandle*);
namespace OHOS { constexpr int GRAPHIC_PIXEL_FMT_RGBA_1010102 = 34; }
#include "panther_metadata.h"
using namespace OHOS::PantherMetadata;
#undef assert
#define assert(expr) do { if (!(expr)) { fprintf(stderr, "failed line %d: %s\n", __LINE__, #expr); _exit(2); } } while (0)

static void Transfer(int sock, BufferHandle& h, bool send)
{
    alignas(cmsghdr) char control[CMSG_SPACE(2 * sizeof(int))] {};
    int fds[] = {h.fd, h.reserve[0]};
    iovec parts[] = {{&h, sizeof(h)}, {&h.reserve[1], sizeof(int)}};
    msghdr msg {};
    msg.msg_control = control;
    msg.msg_controllen = sizeof(control);
    msg.msg_iov = parts;
    msg.msg_iovlen = 2;
    auto hdr = CMSG_FIRSTHDR(&msg);
    constexpr ssize_t size = sizeof(h) + sizeof(int);
    if (send) {
        hdr->cmsg_level = SOL_SOCKET;
        hdr->cmsg_type = SCM_RIGHTS;
        hdr->cmsg_len = CMSG_LEN(sizeof(fds));
        memcpy(CMSG_DATA(hdr), fds, sizeof(fds));
        assert(sendmsg(sock, &msg, 0) == size);
    } else {
        assert(recvmsg(sock, &msg, 0) == size && !(msg.msg_flags & MSG_CTRUNC));
        assert(hdr->cmsg_type == SCM_RIGHTS && hdr->cmsg_len == CMSG_LEN(sizeof(fds)));
        memcpy(fds, CMSG_DATA(hdr), sizeof(fds));
        h.fd = fds[0];
        h.reserve[0] = fds[1];
        assert(Tagged(h) && h.fd >= 0 && h.reserve[0] >= 0);
    }
}

static void Consumer(int sock)
{
    auto h = AllocateBufferHandle(1, 1);
    assert(h);
    Transfer(sock, *h, false);
    Page p(*h);
    std::vector<uint8_t> got;
    for (unsigned k = 1; k <= LAST; ++k) {
        assert(p.Read(k, &got) == Page::FOUND && got == std::vector<uint8_t>(k == LAST ? 3064 : 248, k));
    }
    assert(p.Write(4, nullptr));
    std::vector<uint8_t> empty;
    assert(p.Write(3, &empty));
    assert(FreeBufferHandle(h) == 0);
}

int main()
{
    alarm(15);
    auto handles = dlopen("libbuffer_handle.z.so", RTLD_NOW);
    if (!handles) { puts(dlerror()); return 1; }
    AllocateBufferHandle = reinterpret_cast<decltype(AllocateBufferHandle)>(dlsym(handles, "AllocateBufferHandle"));
    FreeBufferHandle = reinterpret_cast<decltype(FreeBufferHandle)>(dlsym(handles, "FreeBufferHandle"));
    assert(AllocateBufferHandle && FreeBufferHandle);
    int sv[2];
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, sv) == 0);
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        close(sv[0]);
        Consumer(sv[1]);
        _exit(0);
    }
    close(sv[1]);
    auto lib = dlopen("/vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so", RTLD_NOW);
    if (!lib) { puts(dlerror()); return 1; }
#define GBM(type, name) reinterpret_cast<type>(dlsym(lib, "_ZN4OHOS3HDI7DISPLAY" name))
    auto init = GBM(int(*)(), "20GbmGrallocInitializeEv");
    auto alloc = GBM(int(*)(const Info*, BufferHandle**), "11GbmAllocMemEPKNS0_7Display6Buffer4V1_09AllocInfoEPP12BufferHandle");
    auto release = GBM(void(*)(BufferHandle*), "10GbmFreeMemEP12BufferHandle");
    auto stop = GBM(int(*)(), "22GbmGrallocUninitializeEv");
    assert(init && alloc && release && stop && init() == 0);
    BufferHandle* h = nullptr;
    Info info {1080, 2292, 0x308, 34, 0};
    assert(alloc(&info, &h) == 0 && h && !Tagged(*h));
    int dma = h->fd;
    assert(Attach(h) && h->fd == dma && !Attach(h));
    int meta = h->reserve[0];
    assert(ftruncate(meta, 0) < 0);
    {
        Page page(*h);
        for (unsigned k = 1; k <= LAST; ++k) {
            std::vector<uint8_t> data(k == LAST ? 3064 : 248, k);
            assert(page.Read(k, nullptr) == Page::ABSENT && page.Write(k, &data));
            data.push_back(0);
            assert(!page.Write(k, &data));
        }
        Transfer(sv[0], *h, true);
        int status;
        assert(waitpid(pid, &status, 0) == pid && status == 0);
        std::vector<uint8_t> value {1};
        assert(page.Read(3, &value) == Page::FOUND && value.empty());
        assert(page.Read(4, nullptr) == Page::ABSENT);
        assert(page.Read(0, nullptr) == Page::ERROR && !page.Write(6, nullptr));
    }
    close(sv[0]);
    h->reserve[1] = 0;
    assert(Page(*h).Read(1, nullptr) == Page::ERROR);
    release(h);
    assert(fcntl(meta, F_GETFD) < 0 && fcntl(dma, F_GETFD) < 0);
    assert(stop() == 0);
    puts("GBM 1080x2292 fmt=34 SCM_RIGHTS keys=5 erase=ok empty=ok bounds=ok closed=2");
}
