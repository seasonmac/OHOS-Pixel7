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
#include "display_transport.h"
#include "display_property_internal.h"

static int query_display(int directory, display_reply *value)
{
    struct stat st;
    if (!value || geteuid() != 0 || fstat(directory, &st) || !S_ISDIR(st.st_mode) ||
        st.st_uid != 0 || st.st_gid != 1000 || (st.st_mode & 07777) != 0750) return -1;
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair)) return -1;
    pid_t pid = fork();
    if (!pid) {
        if (fchdir(directory)) _exit(120);
        close(pair[0]);
        if (dup2(pair[1], STDOUT_FILENO) != STDOUT_FILENO) _exit(121);
        run_isolated_client(1);
        _exit(122);
    }
    close(pair[1]);
    return receive_display(pid, pair[0], value);
}

int panther_read_sensor_info(int directory, struct panther_sensor_info *out)
{
    if (!out) return -1;
    memset(out, 0, sizeof(*out));
    out->selector = -1;
#ifdef PANTHER_PANEL
    struct panel_snapshot data;
    if (query_display(directory, &data) != 0) return -1;
    printf("goodix_refresh_hz=%u op_hz=%u hbm_mode=%u\n", data.refresh, data.op, data.hbm);
    int32_t selector = data.selector;
#else
    int32_t selector;
    if (query_display(directory, &selector) != 0) return -1;
#endif
    return assign_display_geometry(selector, out);
}
