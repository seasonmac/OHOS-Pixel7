#include "preview.h"
#include <sys/wait.h>
#include <cassert>
#include <thread>
#include <unistd.h>

using namespace panther;

// No sensor input. Fork to exercise actual descriptor transfer and sealing.
static void testPreview(int mode)
{
    int pair[2];
    assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair));
    pid_t pid = fork();
    assert(pid >= 0);
    assert(dup2(pair[pid == 0], socketFd) == socketFd);
    close(pair[0]);
    close(pair[1]);
    if (!pid) {
        Packet req {};
        assert(receive(req) && req.op == 4 && req.id == 1 && !req.status);
        if (mode == 1) {
            assert(sendPacket({magic, 4, 1, 0}));
        } else if (mode == 2) {
            ScopedFd bad;
            bad.fd = syscall(SYS_memfd_create, "short", MFD_ALLOW_SEALING);
            assert(bad.fd >= 0 && sendPreview(1, 987, bad.fd));
        } else {
            bool sent = producePreview(mode == 3 ? 0 : 1, [&](int fd, uint64_t *ts) {
                assert(ftruncate(fd, 10) != 0);
                *ts = mode == 4 ? 0 : 987;
                return pwrite(fd, "UV", 2, 640*480) == 2;
            });
            assert(sent == (mode != 4));
        }
        _exit(0);
    }
    unsigned calls = 0;
    bool ok = requestPreview(1, [&](const uint8_t *data, size_t size, uint64_t ts) {
        ++calls;
        assert(size == 460800 && ts == 987 && !memcmp(data + 640*480, "UV", 2));
        return mode != 5;
    });
    assert(ok == (mode == 0) && calls == unsigned(mode == 0 || mode == 5));
    close(socketFd);
    int status = 0;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
}

int main()
{
    assert(!call(1, 0));
    int ready[2];
    assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, ready));
    assert(dup2(ready[0], socketFd) == socketFd);
    close(ready[0]);
    assert(!waitReady(true, 10));
    for (unsigned i = 0; i < 7; i++) {
        Packet p[] = {{magic, readyOp, 0, 2}, {}};
        if (i == 1) p[0].status = 1;
        if (i == 2) p[0].id = 1;
        if (i == 3) p[0].op = 1;
        if (i == 4) p[0].tag = 0;
        auto size = i == 5 ? sizeof(p) : i == 6 ? sizeof(Packet) - 1 : sizeof(Packet);
        assert(send(ready[1], p, size, 0) == static_cast<ssize_t>(size));
        assert(waitReady(true, 100) == (i == 0));
    }
    close(ready[1]);
    close(socketFd);
    for (int i = 0; i < 6; ++i) testPreview(i);
    for (unsigned mode = 0; mode < 12; ++mode) {
        int pair[2];
        assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair));
        assert(dup2(pair[0], socketFd) == socketFd);
        close(pair[0]);
        assert(!call(1, 2) && !call(3, 0));
        bool stream = mode >= 7;
        std::thread worker([&] {
            Packet req {};
            assert(recv(pair[1], &req, sizeof(req), 0) == sizeof(req));
            assert(req.tag == magic && req.op == (stream ? 3u : 1u) && !req.id && !req.status);
            req.status = 1;
            if (mode == 1) req.op = 2;
            if (mode == 2) req.id = 1;
            if (mode == 3) req.tag = 0;
            if (mode == 4) req.status = 0;
            if (stream) {
                req.status = mode == 8 ? 9 : mode == 9 ? 0 : 8;
                if (mode == 10) req.op = 1;
                if (mode == 11) req.id = 1;
            }
            if (mode != 5) {
                Packet records[] = {req, req};
                size_t size = mode == 6 ? sizeof(records) : sizeof(req);
                assert(send(pair[1], records, size, MSG_NOSIGNAL) == static_cast<ssize_t>(size));
            }
            close(pair[1]);
        });
        if (stream) {
            uint32_t limit = 99;
            assert(configurePreview(0, limit) == (mode == 7));
            assert(limit == (mode == 7 ? 8u : 0u));
        } else {
            assert(call(1, 0) == (mode == 0));
        }
        worker.join();
        close(socketFd);
    }
}
