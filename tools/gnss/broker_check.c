// Standalone device IPC test. Never link or launch a receiver component.
// Uses a per-process abstract name, not the actual broker address.
#define _GNU_SOURCE
#include "broker_ipc.h"
#include <fcntl.h>
#include <limits.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>

static int checkHeader(int fd, unsigned kind)
{
    Header packet;
    return recv(fd, &packet, sizeof(packet), MSG_TRUNC) == sizeof(packet) &&
        packet.kind == kind && !packet.value;
}
static int writeHeader(int fd, unsigned kind)
{
    Header packet = {kind, 0};
    return send(fd, &packet, sizeof(packet), MSG_NOSIGNAL) == sizeof(packet);
}
static int client(int listener, struct sockaddr_un *addr, socklen_t len)
{
    close(listener);
    if (setgid(LOCATION_UID) || setuid(LOCATION_UID)) return 11;
    int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0 || connect(fd, (struct sockaddr *)addr, len) || !brokerPeer(fd, 0) ||
        fcntl(fd, F_SETFL, 0)) return 12;
    if (sendStart(fd, 1000) || !checkHeader(fd, READY) || !writeHeader(fd, STOP) ||
        !checkHeader(fd, STOPPED)) return 13;
    close(fd);
    return 0;
}
static int passed(int fd, const char *self)
{
    if (fd == BROKER_FD ? fcntl(fd, F_SETFD, 0) < 0 : dup2(fd, BROKER_FD) < 0) return 21;
    if (unshare(CLONE_NEWNS | CLONE_NEWNET)) return 22;
    // Cover the same shell and timeout handoff as the actual private client.
    execl("/bin/sh", "sh", "-c",
          "exec timeout -k 1 4 env \"$1\" endpoint 3<&9 9<&-", "sh", self, (char *)NULL);
    return 23;
}
static int join(pid_t pid)
{
    int status;
    if (waitpid(pid, &status, 0) != pid || !WIFEXITED(status)) return 30;
    return WEXITSTATUS(status);
}

int main(int argc, char **argv)
{
    alarm(9);
    if (geteuid() != 0) return 1;
    if (argc == 2 && !strcmp(argv[1], "endpoint")) {
        if (!brokerPeer(WORKER_FD, LOCATION_UID)) return 24;
        return writeHeader(WORKER_FD, READY) && checkHeader(WORKER_FD, STOP) ? 0 : 25;
    }
    if (argc != 1) return 2;
    char self[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", self, sizeof(self)-1);
    if (n <= 0 || n >= (ssize_t)sizeof(self)-1) return 3;
    self[n] = 0;
    int listener = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    struct sockaddr_un addr = {.sun_family = AF_UNIX};
    int suffix = snprintf(addr.sun_path+1, sizeof(addr.sun_path)-1, "panther.gnss.check.%d", getpid());
    socklen_t len = offsetof(struct sockaddr_un, sun_path) + 1 + suffix;
    if (listener < 0 || bind(listener, (struct sockaddr *)&addr, len) || listen(listener, 1)) return 4;
    pid_t peer = fork();
    if (peer < 0) return 5;
    if (!peer) _exit(client(listener, &addr, len));
    struct pollfd incoming = {listener, POLLIN, 0};
    if (poll(&incoming, 1, 2000) != 1) {
        int rc = join(peer);
        return rc ? rc : 6;
    }
    int fd = accept4(listener, NULL, NULL, SOCK_CLOEXEC);
    close(listener);
    if (fd < 0 || !brokerPeer(fd, LOCATION_UID) || readStart(fd) != 1000) return 7;
    pid_t worker = fork();
    if (worker < 0) return 8;
    if (!worker) _exit(passed(fd, self));
    int rc = join(worker);
    if (!rc && !writeHeader(fd, STOPPED)) rc = 9;
    close(fd);
    int result = join(peer);
    printf("ipc_worker=%d ipc_client=%d\n", rc, result);
    if (rc || result) return rc ? rc : result;
    puts("broker_ipc=verified uid=1022 seqpacket=1 private_ns=1 fd9_to_3=1 receiver=off");
    return 0;
}
