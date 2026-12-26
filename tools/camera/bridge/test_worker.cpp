#include "worker.h"
#include <cassert>
#include <chrono>
#include <csignal>
#include <pthread.h>
#include <thread>
#include <unistd.h>

using namespace panther;

static void interrupted(int) {}

int main()
{
#ifdef HWL_KIT_STREAM
    static_assert(KitRun::minimum == 1 && KitRun::maximum == 120);
    // Test every stop point, including asymmetric front/back durations.
    for (unsigned first = 1; first <= 120; ++first) {
        KitRun stream;
        for (unsigned id = 0; id < 2; ++id) {
            assert(stream.Open(id) && !stream.Close(id));
            for (unsigned i = 0; i < (id ? 121 - first : first); ++i) assert(stream.Delivered(id));
            assert(stream.Close(id) && !stream.Delivered(id));
        }
        assert(stream.Complete());
    }
#else
    static_assert(KitRun::minimum == 8 && KitRun::maximum == 8);
#endif
    KitRun run;
    assert(!run.Open(1) && !run.Delivered(0) && !run.Close(0));
    for (unsigned id = 0; id < 2; ++id) {
        assert(!run.Complete() && run.Open(id) && !run.Open(id));
        assert(!run.Delivered(1 - id));
        for (unsigned i = 0; i < KitRun::maximum; ++i) {
            if (i < KitRun::minimum) assert(!run.Close(id));
            assert(run.Delivered(id));
        }
        assert(!run.Delivered(id) && !run.Close(1 - id));
        assert(run.Close(id) && !run.Close(id));
    }
    assert(run.Complete() && !run.Open(0) && !run.Open(2));

    // On macOS datagrams preserve message boundaries like Linux SEQPACKET.
    int pair[2];
#ifdef __linux__
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair) == 0);
#else
    assert(socketpair(AF_UNIX, SOCK_DGRAM, 0, pair) == 0);
#endif
    struct sigaction action {};
    sigemptyset(&action.sa_mask);
    action.sa_handler = interrupted;
    assert(sigaction(SIGUSR1, &action, nullptr) == 0);
    Packet req{}, open{magic, 1, 1, 0};
    pthread_t owner = pthread_self();
    std::thread sender([&] {
        for (int i = 0; i < 15; ++i) {
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
            assert(!pthread_kill(owner, SIGUSR1));
        }
        assert(send(pair[1], &open, sizeof(open), 0) == sizeof(open));
    });
    assert(nextCommand(req, pair[0], 30) == Command::Failed);
    assert(nextCommand(req, pair[0], 1000) == Command::Packet && req.id == 1 && req.op == 1);
    sender.join();
    Packet longPacket[]{open, open};
    assert(send(pair[1], longPacket, sizeof(longPacket), 0) == sizeof(longPacket));
    assert(nextCommand(req, pair[0], 100) == Command::Failed);
    for (auto invalid : {Packet{0,1,1,0}, Packet{magic,1,2,0}, Packet{magic,2,1,1}, Packet{magic,5,1,0}}) {
        assert(send(pair[1], &invalid, sizeof(invalid), 0) == sizeof(invalid));
        assert(nextCommand(req, pair[0], 100) == Command::Failed);
    }
    close(pair[0]);
    close(pair[1]);
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, pair) == 0);
    close(pair[1]);
    assert(nextCommand(req, pair[0], 100) == Command::Eof);
    close(pair[0]);
}
