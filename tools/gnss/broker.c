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

#ifdef GNSS_MULTI_SESSION
#include <signal.h>
#include <sys/stat.h>

// --multi keeps only the listener between requests. SIGTERM/INT/HUP close
// the active transport so the private client follows its normal stop path.
static volatile sig_atomic_t quitting;
static int multiSession;

static void quit(int sig)
{
    (void)sig;
    quitting = 1;
}

static int readNode(const char *path, char *buf, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -1;
    ssize_t n = read(fd, buf, size - 1);
    close(fd);
    if (n < 0 || (size_t)n == size - 1) return -1;
    buf[n] = 0;
    return 0;
}

static int recovered(void)
{
    // A failed handle can mean either clean teardown after peer loss or
    // a failed recovery. Do not re-arm with stale resources in the latter case.
    struct stat st;
    if (lstat("/data/local/tmp/panther-gnss-session", &st) == 0 || errno != ENOENT) return 0;
    const char *nodes[] = {"/sys/bus/spi/devices/spi5.0/nstandby",
        "/sys/bus/spi/devices/spi5.0/sspmcureq", "/sys/module/bcm47765/refcnt"};
    char buf[8192];
    for (size_t i = 0; i < sizeof(nodes)/sizeof(nodes[0]); ++i) {
        if (readNode(nodes[i], buf, sizeof(buf)) || (strcmp(buf, "0\n") && strcmp(buf, "0"))) return 0;
    }
    return !readNode("/sys/power/wake_lock", buf, sizeof(buf)) && !strstr(buf, "panther_gnss_");
}

static int waitSession(pid_t child, int fd)
{
    int status, closing = 0;
    for (;;) {
        if (quitting && !closing) {
            shutdown(fd, SHUT_RDWR);
            closing = 1;
        }
        pid_t result = waitpid(child, &status, WNOHANG);
        if (result == child) break;
        if (result < 0 && errno != EINTR) { quitting = 1; return 1; }
        // The existing session watchdog bounds daemon and client lifetimes.
        // Do not signal the process group during its recovery trap.
        (void)poll(NULL, 0, 50);
    }
    return !WIFEXITED(status) || WEXITSTATUS(status) != 0;
}
#endif

static int launch(int fd, int rate)
{
    char interval[16];
    snprintf(interval, sizeof(interval), "%d", rate);
    pid_t pid = fork();
    if (pid < 0) return 1;
    if (!pid) {
#ifdef GNSS_MULTI_SESSION
        if (multiSession && setpgid(0, 0)) _exit(125);
#endif
        if (fd == BROKER_FD ? fcntl(fd, F_SETFD, 0) < 0 : dup2(fd, BROKER_FD) < 0) _exit(125);
        if (syscall(SYS_close_range, 3U, BROKER_FD-1, 0U) ||
            syscall(SYS_close_range, BROKER_FD+1, ~0U, 0U)) _exit(125);
        char *args[] = {"/bin/sh", ENTRY, "handle", interval, NULL};
        char *env[] = {"PATH=/system/bin:/bin", NULL};
        execve(args[0], args, env);
        _exit(126);
    }
#ifdef GNSS_MULTI_SESSION
    if (multiSession) return waitSession(pid, fd);
#endif
    int status;
    while (waitpid(pid, &status, 0) < 0) if (errno != EINTR) return 1;
    return !WIFEXITED(status) || WEXITSTATUS(status) != 0;
}

#ifdef GNSS_MULTI_SESSION
static int arm(void)
{
    struct sockaddr_un addr = {0};
    socklen_t len = brokerAddress(&addr);
    int listener = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (listener < 0) return -1;
    if (bind(listener, (struct sockaddr *)&addr, len) || listen(listener, 1)) {
        close(listener);
        return -1;
    }
    return listener;
}

static int serveMany(void)
{
    struct sigaction action = {0};
    action.sa_handler = quit;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) || sigaction(SIGINT, &action, NULL) ||
        sigaction(SIGHUP, &action, NULL)) return 3;
    multiSession = 1;
    int listener = arm();
    if (listener < 0) return 2;
    puts("receiver_broker=multi_armed");
    fflush(stdout);
    while (!quitting) {
        struct pollfd pending = {listener, POLLIN, 0};
        int n = poll(&pending, 1, 500);
        if (!n || (n < 0 && errno == EINTR)) continue;
        if (n < 0 || pending.revents != POLLIN) { close(listener); return 3; }
        int fd = accept4(listener, NULL, NULL, SOCK_CLOEXEC);
        if (fd < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (fd < 0) { close(listener); return 3; }
        int rate = brokerPeer(fd, LOCATION_UID) ? readStart(fd) : -1;
        if (rate < 0 || quitting) { close(fd); continue; }
        // Close admission completely while busy. Queued requests are
        // discarded; nothing received during cleanup may start a new fix.
        close(listener);
        int failed = launch(fd, rate);
        int safe = !failed || recovered();
        // Rearm before acknowledging STOP so an immediate retry can connect.
        listener = safe && !quitting ? arm() : -1;
        Header h = {failed ? ERROR_REPORT : STOPPED, 0};
        (void)send(fd, &h, sizeof(h), MSG_NOSIGNAL | MSG_DONTWAIT);
        close(fd);
        if (!safe) return 4;
        if (listener < 0) return quitting ? 0 : 3;
    }
    close(listener);
    return 0;
}
#endif

int main(int argc, char **argv)
{
    if (geteuid() != 0) return 1;
    if (argc == 2 && !strcmp(argv[1], "verify")) {
        struct pollfd e = {BROKER_FD, POLLIN, 0};
        return !brokerPeer(BROKER_FD, LOCATION_UID) || poll(&e, 1, 0) != 0;
    }
#ifdef GNSS_MULTI_SESSION
    if (argc == 2 && !strcmp(argv[1], "--multi")) return serveMany();
#endif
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
