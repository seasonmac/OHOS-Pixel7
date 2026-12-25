#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include "loopback.h"
#include <cstdio>
#include "../bridge/preview.h"
#include "../nv12_fd.h"
#include <sys/wait.h>

static uint8_t pattern[panther::nv12queue::Bytes];
static void generate(unsigned i)
{
    for (size_t j = 0; j < sizeof(pattern); ++j) pattern[j] = uint8_t(j * 7 + j / 640 + i);
}

static int worker()
{
    static uint8_t packed[nv12::size];
    struct Plane { uint8_t *data; unsigned pixelStride, rowStride; };
    struct { unsigned planeCount; Plane planes[3]; } src {
        3, {{pattern, 1, 640}, {pattern + 640 * 480, 2, 640}, {pattern + 640 * 480 + 1, 2, 640}}
    };
    for (unsigned i = 1; i <= 16; ++i) {
        panther::Packet req {};
        if (!panther::receive(req) || req.id != i % 2 || req.op != 4 || req.status) return 21;
        generate(i);
        if (!panther::producePreview(req.id, [&](int fd, uint64_t *stamp) {
            *stamp = i * 33333333ULL;
            return nv12::validTarget(fd) && nv12::pack(src, packed, sizeof(packed)) &&
                pwrite(fd, packed, sizeof(packed), 0) == sizeof(packed);
        })) return 22;
    }
    return 0;
}

static int consume()
{
    panther::PreviewLoopback loop;
    panther::PreviewQueue queue;
    if (!loop.Open()) return 11;
    if (!queue.Attach(loop.Producer())) return 12;

    for (int i = 1; i <= 16; ++i) {
        generate(i);
        const bool nv21 = i % 2 == 0;
        if (nv21) {
            for (size_t x = 640 * 480; x < sizeof(pattern); x += 2) std::swap(pattern[x], pattern[x + 1]);
        }
        const int64_t stamp = i * 33333333LL;
        if (!panther::requestPreview(i % 2, [&](const uint8_t *data, size_t n, uint64_t ns) {
            return queue.Push(data, n, ns, nv21);
        })) return 13;
        if (!loop.AcquireAndRelease(pattern, sizeof(pattern), nv21)) return 14;
        if (loop.Timestamp() != stamp) return 15;
    }
    queue.Detach();
    return 0;
}

int main()
{
    int pair[2];
    if (fcntl(panther::socketFd, F_GETFD) >= 0 || errno != EBADF ||
        socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair)) return 30;
    pid_t pid = fork();
    if (pid < 0) return 31;
    int own = pair[pid == 0];
    close(pair[pid != 0]);
    if (dup2(own, panther::socketFd) < 0) _exit(32);
    if (own != panther::socketFd) close(own);
    if (!pid) _exit(worker());
    int rc = consume();
    close(panther::socketFd);
    int status = 0;
    if (waitpid(pid, &status, 0) != pid || !WIFEXITED(status)) return 33;
    if (WEXITSTATUS(status)) return WEXITSTATUS(status);
    if (rc) return rc;
    puts("transport=seqpacket sealed=16 worker_reaped=1");
    puts("queue=verified size=640x480 nv12=8 nv21=8 acquired=16 released=16");
}
