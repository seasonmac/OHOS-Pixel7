// Portable regression test. Only replays a previously observed display
// selector, never a successful HAL call or a device authentication result.
#include "display_transport.h"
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

int main(int argc, char **argv)
{
    const int32_t input = argc == 2 ? atoi(argv[1]) : -1;
    exchange(input, 4, 0, 0, 0);
    exchange(input, 3, 1, 0, 0);
    exchange(input, 8, 1, 0, 0);
    exchange(input, 4, 2, 0, 0);
    exchange(input, 4, 1, 1, 0);
    exchange(input, 4, 1, -1, 0);
    if (input > 0) exchange(input, 4, 1, 0, 1);
}
