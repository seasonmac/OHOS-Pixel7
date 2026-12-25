#include "channel.h"
#include <cassert>
#include <thread>
#include <unistd.h>

using namespace panther;

int main()
{
    assert(!call(1, 0));
    for (unsigned mode = 0; mode < 7; ++mode) {
        int pair[2];
        assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair));
        assert(dup2(pair[0], socketFd) == socketFd);
        close(pair[0]);
        assert(!call(1, 2) && !call(3, 0));
        std::thread worker([&] {
            Packet req {};
            assert(recv(pair[1], &req, sizeof(req), 0) == sizeof(req));
            assert(req.tag == magic && req.op == 1 && !req.id && !req.status);
            req.status = 1;
            if (mode == 1) req.op = 2;
            if (mode == 2) req.id = 1;
            if (mode == 3) req.tag = 0;
            if (mode == 4) req.status = 0;
            if (mode != 5) {
                Packet records[] = {req, req};
                size_t size = mode == 6 ? sizeof(records) : sizeof(req);
                assert(send(pair[1], records, size, MSG_NOSIGNAL) == static_cast<ssize_t>(size));
            }
            close(pair[1]);
        });
        assert(call(1, 0) == (mode == 0));
        worker.join();
        close(socketFd);
    }
}
