// Exercise the callback-owned fence boundary with pipes. No camera buffers.
#include "nv12_pool.h"
#include <cassert>
#include <chrono>
#include <csignal>
#include <thread>
#include <pthread.h>

using namespace std::chrono_literals;

static void noop(int) {}

static void InterruptedWait(bool deliver)
{
    int pipefd[2];
    assert(pipe(pipefd) == 0);
    nv12::Returns pending;
    assert(pending.Add(1, 1, pipefd[0]));
    close(pipefd[0]); // Simulate the HAL invalidating its borrowed descriptor.
    pthread_t mainThread = pthread_self();
    std::thread sender([&] {
        for (unsigned i = 0; i < 8; ++i) {
            std::this_thread::sleep_for(10ms);
            assert(pthread_kill(mainThread, SIGUSR1) == 0);
        }
        if (deliver) assert(write(pipefd[1], "x", 1) == 1);
    });
    panther::Deadline deadline(deliver ? 1000 : 40);
    assert(pending.Wait(deadline) == deliver);
    if (!deliver) assert(deadline.Remaining() == 0);
    sender.join();
    close(pipefd[1]);
}

int main()
{
    struct sigaction action{};
    sigemptyset(&action.sa_mask);
    action.sa_handler = noop;
    assert(sigaction(SIGUSR1, &action, nullptr) == 0);
    nv12::Returns pool;
    assert(!pool.Complete(0));
    assert(!pool.Add(0, 1));
    assert(!pool.Add(1, 0));
    assert(!pool.Add(9, 9));
    assert(!pool.Add(1, 1, -2));
    for (unsigned frame = 1; frame <= 8; ++frame) {
        pool.Clear();
        for (unsigned id = 8; id; --id) {
            int pair[2];
            assert(pipe(pair) == 0);
            assert(write(pair[1], "x", 1) == 1);
            assert(pool.Add(id, 8, pair[0]));
            assert(!pool.Add(id, 8, pair[0]));
            assert(pool.Complete(8) == (id == 1));
            assert(fcntl(pair[0], F_GETFD) >= 0);
            close(pair[0]);
            // Keep writers open until their duplicates have been consumed.
            static int writers[8];
            writers[id - 1] = pair[1];
            if (id == 1) {
                assert(pool.Mask() == 255);
                assert(pool.Wait(panther::Deadline(200)));
                for (int fd : writers) close(fd);
            }
        }
    }
    pool.Clear();
    int broken[2];
    assert(pipe(broken) == 0);
    assert(pool.Add(1, 2) && pool.Add(2, 2, broken[0]));
    close(broken[0]);
    close(broken[1]);
    assert(!pool.Wait(panther::Deadline(100))); // HUP does not signal a valid fence.
    InterruptedWait(false);
    InterruptedWait(true);
}
