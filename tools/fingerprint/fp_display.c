// One-shot OHOS native client for the stock Android board/display selector.
// No background service, Binder registration, storage or authentication.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <limits.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include "init_isolation.h"
#include "cp3a_geometry.h"

extern int print_display_property(int32_t observed);

static int query_display(int32_t *value)
{
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair)) return -1;
    pid_t pid = fork();
    if (!pid) {
        close(pair[0]);
        if (dup2(pair[1], STDOUT_FILENO) != STDOUT_FILENO) _exit(121);
        run_isolated_client(1);
        _exit(122);
    }
    close(pair[1]);
    int status = -1;
    pid_t waited;
    do {
        waited = pid > 0 ? waitpid(pid, &status, 0) : -1;
    } while (pid > 0 && waited < 0 && errno == EINTR);
    // Require normal exit and exactly one complete response. No cached
    // selector, environment override, raw log parsing or fallback value.
    int32_t extra;
    int ok = waited > 0 && WIFEXITED(status) && WEXITSTATUS(status) == 0 &&
        recv(pair[0], value, sizeof(*value), MSG_TRUNC | MSG_DONTWAIT) == sizeof(*value) &&
        recv(pair[0], &extra, sizeof(extra), MSG_DONTWAIT) == 0;
    close(pair[0]);
    if (!ok) fprintf(stderr, "display_child_status=%d\n", status);
    return ok ? 0 : -1;
}

int main(int argc, char **argv)
{
    (void)argv;
    struct stat st;
    if (argc != 1 || geteuid() != 0 || stat(".", &st) || st.st_uid != 0 ||
        st.st_gid != 1000 || (st.st_mode & 0777) != 0750) return 2;
    int32_t type;
    if (query_display(&type)) return 3;
    printf("hal_display_type=%d\n", type);
    if (type != CP3A_PANTHER_SELECTOR) return 4;
    printf("static_config display_type=%d x=%d y=%d radius_px=%d\n",
        type, CP3A_X, CP3A_Y, CP3A_RADIUS);
    return print_display_property(type);
}
