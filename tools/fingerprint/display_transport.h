#pragma once
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

#ifdef PANTHER_PANEL
#include "panel_snapshot.h"
typedef struct panel_snapshot display_reply;
#else
typedef int32_t display_reply;
#endif

// Takes ownership of the parent endpoint. Never return a partial selector,
// or a selector that came from a process which later failed.
static int receive_display(pid_t child, int fd, display_reply *value)
{
    int status = -1;
    pid_t waited;
    do {
        waited = child > 0 ? waitpid(child, &status, 0) : -1;
    } while (child > 0 && waited < 0 && errno == EINTR);
    unsigned char bytes[sizeof(display_reply) + 1];
    unsigned char extra;
    int ok = value && waited == child && child > 0 && WIFEXITED(status) &&
        WEXITSTATUS(status) == 0 &&
        recv(fd, bytes, sizeof(bytes), MSG_DONTWAIT) == sizeof(display_reply) &&
        recv(fd, &extra, sizeof(extra), MSG_DONTWAIT) == 0;
    close(fd);
    if (!ok) return -1;
    memcpy(value, bytes, sizeof(*value));
    return 0;
}
