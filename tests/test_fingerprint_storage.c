// Linux host only. Test the actual fork/socketpair event path. Never open power nodes.
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

static int capture[2];
static int expect_acquire;
static int capture_open(const char *path, int flags)
{
    assert(!strcmp(path, expect_acquire ? "/sys/power/wake_lock" : "/sys/power/wake_unlock"));
    assert(flags == (O_WRONLY | O_CLOEXEC | O_NOFOLLOW));
    return dup(capture[1]);
}
#define open capture_open
#include "../tools/fingerprint/storage_bridge.c"
#include "../tools/fingerprint/storage_wake.h"
#undef open

static void test_wake(void)
{
    assert(pipe(capture) == 0);
    assert(acquire_wake_lock(0, "ufs_seq_wakelock") == -1 && errno == EINVAL);
    assert(acquire_wake_lock(1, "unexpected") == -1 && errno == EINVAL);
    assert(release_wake_lock(NULL) == -1 && errno == EINVAL);
    for (int i = 1; i >= 0; --i) {
        expect_acquire = i;
        int rc = kernel_wake(i);
        assert(!rc);
        char buf[80], expected[80];
        int n = snprintf(expected, sizeof(expected), "panther_ufs_seq_%ld%s",
                         (long)getpid(), i ? " 60000000000" : "");
        assert(read(capture[0], buf, sizeof(buf)) == n);
        assert(!memcmp(buf, expected, n));
    }
    close(capture[1]);
    close(capture[0]);
    expect_acquire = 1;
    assert(acquire_wake_lock(1, "ufs_seq_wakelock") == -1 && errno == EBADF);
}

int main(void)
{
    test_wake();
    int sv[2];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sv) == 0);
    assert(notify(sv[1], READY, "1") == -1 && errno == EPROTOTYPE);
    close(sv[0]);
    close(sv[1]);
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, sv) == 0);
    assert(notify(sv[1], READY, "1") == -1 && errno == EPERM);
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        close(sv[0]);
        assert(dup2(sv[1], 197) == 197);
        assert(acquire_wake_lock(1, "ufs_seq_wakelock") == 0);
        assert(release_wake_lock("ufs_seq_wakelock") == 0);
        close(197);
        assert(dup2(sv[1], CONTROL_FD) == CONTROL_FD);
        close(sv[1]);
        assert(property_set(NULL, "1") == -1);
        assert(property_set(READY, NULL) == -1);
        assert(property_set(READY, "0") == -1);
        assert(property_set(READY_RW, "true") == -1);
        assert(property_set(READY "_other", "1") == -1);
        assert(property_set(READY_RW, "1") == 0);
        assert(property_set(READY, "1") == 0);
        close(CONTROL_FD);
        assert(property_set(READY, "1") == -1 && errno == EBADF);
        _exit(0);
    }
    close(sv[1]);
    char buf[80];
    for (int i = 1; i >= 0; --i) {
        assert(recv(sv[0], buf, sizeof(buf), 0) == 1 && buf[0] == i);
        assert(send(sv[0], buf, 1, 0) == 1);
    }
    const char *events[] = {READY_RW "=1", READY "=1"};
    for (int i = 0; i < 2; ++i) {
        assert(recv(sv[0], buf, sizeof(buf), 0) == (ssize_t)strlen(events[i]));
        assert(!memcmp(buf, events[i], strlen(events[i])));
    }
    assert(recv(sv[0], buf, sizeof(buf), 0) == 0);
    int status;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    close(sv[0]);
    puts("storage bridge tests passed");
}
