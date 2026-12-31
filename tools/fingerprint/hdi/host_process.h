#pragma once
#include <fcntl.h>
#include <signal.h>
#include <linux/capability.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include "host_handoff.h"
#include "../display_sensor.h"

// Called only in the child, before loading the driver, IPC or service.
static void host_child(int endpoint, pid_t parent)
{
    alarm(35);
    // Keep failures attributable even when the parent sees only EPIPE.
#define HOST_CHECK(code, stage, expr) do { \
    errno = 0; \
    if (!(expr)) { \
        int error = errno; \
        printf("host_error=%s errno=%d uid=%u gid=%u\n", stage, error, getuid(), getgid()); \
        _exit(code); \
    } \
} while (0)
    HOST_CHECK(45, "descriptor", dup2(endpoint, 3) == 3);
    HOST_CHECK(46, "close", !syscall(SYS_close_range, 4u, ~0u, 0u));
    // A forked host must never see the Android runtime. A mode check
    // alone is not proof of isolation on a development kernel.
    struct stat before, hidden;
    HOST_CHECK(56, "runtime_source", !lstat("runtime", &before) && S_ISDIR(before.st_mode) &&
        !before.st_uid && before.st_gid == 1000 && (before.st_mode & 07777) == 0750);
    HOST_CHECK(57, "runtime_namespace", !unshare(CLONE_NEWNS) &&
        !mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL));
    HOST_CHECK(58, "runtime_mask", !mount("tmpfs", "runtime", "tmpfs",
        MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC, "mode=0000,size=4k") &&
        !lstat("runtime", &hidden) && hidden.st_dev != before.st_dev);
    HOST_CHECK(47, "no_new_privs", !prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0));
    HOST_CHECK(48, "groups", !setgroups(0, NULL));
    // Match the established OHOS credential transition used by the camera
    // and GNSS hosts. From root, setgid/setuid also drop the saved IDs.
    HOST_CHECK(49, "gid", !setgid(FP_HOST_ID));
    HOST_CHECK(50, "uid", !setuid(FP_HOST_ID));
    struct __user_cap_header_struct hdr = {_LINUX_CAPABILITY_VERSION_3, 0};
    struct __user_cap_data_struct caps[2] = {0};
    HOST_CHECK(59, "capabilities", !syscall(SYS_capset, &hdr, caps) &&
        !syscall(SYS_capget, &hdr, caps) && !caps[0].effective && !caps[1].effective &&
        !caps[0].permitted && !caps[1].permitted && !caps[0].inheritable && !caps[1].inheritable);
    HOST_CHECK(51, "dumpable", !prctl(PR_SET_DUMPABLE, 0));
    HOST_CHECK(52, "parent_signal", !prctl(PR_SET_PDEATHSIG, SIGKILL));
    HOST_CHECK(53, "parent", getppid() == parent);
    HOST_CHECK(54, "identity", getuid() == FP_HOST_ID && geteuid() == FP_HOST_ID &&
        getgid() == FP_HOST_ID && getegid() == FP_HOST_ID && getgroups(0, NULL) == 0);
    int dir = openat(AT_FDCWD, "runtime", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    int dir_err = errno;
    int file = openat(AT_FDCWD, "runtime/goodix-display", O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    int file_err = errno;
    printf("runtime_dir_open=%d dir_errno=%d runtime_file_open=%d file_errno=%d caps=0\n",
        dir, dir_err, file, file_err);
    HOST_CHECK(55, "runtime", dir < 0 && (dir_err == EACCES || dir_err == EPERM) &&
        file < 0 && (file_err == EACCES || file_err == EPERM || file_err == ENOENT));
#undef HOST_CHECK
    printf("host_uid=%u host_gid=%u groups=0 runtime_access=denied\n", getuid(), getgid());
    _exit(run());
}

// SOCK_SEQPACKET stores the credentials of the creator. The unprivileged
// child keeps only the read half, and the parent accepts no requests.
static int handoff(void)
{
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair)) return 41;
    if (shutdown(pair[0], SHUT_RD) || shutdown(pair[1], SHUT_WR)) return 42;
    pid_t parent = getpid();
    pid_t pid = fork();
    if (!pid) {
        close(pair[0]);
        host_child(pair[1], parent);
    }
    close(pair[1]);
    if (pid < 0) { close(pair[0]); return 43; }
    int fd = open("runtime", O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    struct panther_sensor_info info;
    int query = fd >= 0 ? panther_read_sensor_info(fd, &info) : -2;
    int ok = !query &&
        send(pair[0], &info.selector, sizeof(info.selector), MSG_NOSIGNAL) == sizeof(info.selector);
    if (!ok) printf("parent_query=%d handoff_errno=%d\n", query, errno);
    if (fd >= 0) close(fd);
    close(pair[0]);
    int status = -1;
    pid_t waited;
    do {
        waited = waitpid(pid, &status, 0);
    } while (waited < 0 && errno == EINTR);
    printf("selector_sent=%d host_status=%d\n", ok, status);
    return waited == pid && ok && WIFEXITED(status) ? WEXITSTATUS(status) : 44;
}
