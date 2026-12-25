// One explicitly armed HDI session. No radio or namespace work before START.
#define _GNU_SOURCE
#include "broker_ipc.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>

#define ENTRY "/vendor/bin/panther_gnss/receiver"

static int launch(int fd, int rate)
{
    char interval[16];
    snprintf(interval, sizeof(interval), "%d", rate);
    pid_t pid = fork();
    if (pid < 0) return 1;
    if (!pid) {
        if (fd == BROKER_FD ? fcntl(fd, F_SETFD, 0) < 0 : dup2(fd, BROKER_FD) < 0) _exit(125);
        if (syscall(SYS_close_range, 3U, BROKER_FD-1, 0U) ||
            syscall(SYS_close_range, BROKER_FD+1, ~0U, 0U)) _exit(125);
        char *args[] = {"/bin/sh", ENTRY, "handle", interval, NULL};
        char *env[] = {"PATH=/system/bin:/bin", NULL};
        execve(args[0], args, env);
        _exit(126);
    }
    int status;
    while (waitpid(pid, &status, 0) < 0) if (errno != EINTR) return 1;
    return !WIFEXITED(status) || WEXITSTATUS(status) != 0;
}

int main(int argc, char **argv)
{
    if (geteuid() != 0) return 1;
    if (argc == 2 && !strcmp(argv[1], "verify")) {
        struct pollfd e = {BROKER_FD, POLLIN, 0};
        return !brokerPeer(BROKER_FD, LOCATION_UID) || poll(&e, 1, 0) != 0;
    }
    if (argc != 1) return 2;
    int listener = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    struct sockaddr_un addr = {0};
    socklen_t len = brokerAddress(&addr);
    if (listener < 0 || bind(listener, (struct sockaddr *)&addr, len) || listen(listener, 1)) return 2;
    puts("receiver_broker=armed");
    fflush(stdout);
    for (;;) {
        int fd = accept4(listener, NULL, NULL, SOCK_CLOEXEC);
        if (fd < 0 && errno == EINTR) continue;
        if (fd < 0) return 3;
        int rate = brokerPeer(fd, LOCATION_UID) ? readStart(fd) : -1;
        if (rate < 0) { close(fd); continue; }
        close(listener);
        int failed = launch(fd, rate);
        // gps-client acknowledges only via its exit status in this mode.
        // Expose STOPPED only after the outer recovery trap has succeeded.
        Header h = {failed ? ERROR_REPORT : STOPPED, 0};
        if (send(fd, &h, sizeof(h), MSG_NOSIGNAL | MSG_DONTWAIT) != sizeof(h)) failed = 1;
        close(fd);
        return failed;
    }
}
