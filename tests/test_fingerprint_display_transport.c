// Portable regression test. Only replays a previously observed display
// selector, never a successful HAL call or a device authentication result.
#include "display_transport.h"
#include "hdi/host_handoff.h"
#include <assert.h>
#include <stdlib.h>
#include <signal.h>
#include <fcntl.h>
#include <stdio.h>

static void exchange(int32_t input, int size, int copies, int status, int success)
{
    int pair[2];
#ifdef __APPLE__
    // Darwin lacks AF_UNIX SOCK_SEQPACKET. Exercise byte counts, peer
    // closure and wait status with a local stream on the host.
    const int transport = SOCK_STREAM;
#else
    const int transport = SOCK_SEQPACKET;
#endif
    assert(socketpair(AF_UNIX, transport, 0, pair) == 0);
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        close(pair[0]);
        int32_t data[] = {input, input};
        for (int i = 0; i < copies; ++i)
            if (send(pair[1], data, size, 0) != size) _exit(5);
        close(pair[1]);
        if (status < 0) raise(SIGKILL);
        _exit(status);
    }
    close(pair[1]);
    int32_t output = -1;
    assert((receive_display(pid, pair[0], &output) == 0) == success);
    assert(output == (success ? input : -1));
    assert(fcntl(pair[0], F_GETFD) < 0 && errno == EBADF);
    assert(waitpid(pid, NULL, WNOHANG) < 0 && errno == ECHILD);
}

static void host_exchange(int32_t input, int size, int copies, int success)
{
    int pair[2];
#ifdef __APPLE__
    assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, pair));
#else
    assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair));
#endif
    assert(!shutdown(pair[0], SHUT_RD));
    assert(!shutdown(pair[1], SHUT_WR));
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        close(pair[0]);
        int32_t observed = -1;
        int valid = read_one_selector(pair[1], &observed) == 0;
        close(pair[1]);
        _exit(valid == success && observed == (success ? input : -1) ? 0 : 1);
    }
    close(pair[1]);
    int32_t data[] = {input, input};
    for (int i = 0; i < copies; ++i) assert(send(pair[0], data, size, 0) == size);
    close(pair[0]);
    int status;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
}

int main(int argc, char **argv)
{
    const int32_t input = argc == 2 ? atoi(argv[1]) : -1;
    exchange(input, 4, 0, 0, 0);
    exchange(input, 3, 1, 0, 0);
    exchange(input, 8, 1, 0, 0);
    exchange(input, 4, 2, 0, 0);
    exchange(input, 4, 1, 1, 0);
    exchange(input, 4, 1, -1, 0);
    host_exchange(input, 4, 0, 0);
    host_exchange(input, 3, 1, 0);
    host_exchange(input, 8, 1, 0);
    host_exchange(input, 4, 2, 0);
    if (input > 0) {
        exchange(input, 4, 1, 0, 1);
        host_exchange(input, 4, 1, 1);
    }
}
