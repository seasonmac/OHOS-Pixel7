#pragma once
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

// Takes ownership of the parent endpoint. Never return a partial selector,
// or a selector that came from a process which later failed.
static int receive_display(pid_t child, int fd, int32_t *value)
{
    int status = -1;
    pid_t waited;
    do {
        waited = child > 0 ? waitpid(child, &status, 0) : -1;
    } while (child > 0 && waited < 0 && errno == EINTR);
    unsigned char bytes[sizeof(int32_t) + 1];
    unsigned char extra;
    int ok = value && waited == child && child > 0 && WIFEXITED(status) &&
        WEXITSTATUS(status) == 0 &&
        recv(fd, bytes, sizeof(bytes), MSG_DONTWAIT) == sizeof(int32_t) &&
        recv(fd, &extra, sizeof(extra), MSG_DONTWAIT) == 0;
    close(fd);
    if (!ok) return -1;
    memcpy(value, bytes, sizeof(*value));
    return 0;
}
