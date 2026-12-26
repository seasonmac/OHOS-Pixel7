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
#include <time.h>

// --multi keeps only the listener between requests. SIGTERM/INT/HUP close
// the active transport so the private client follows its normal stop path.
static volatile sig_atomic_t quitting;
static int multiSession;

// A nonblocking self-pipe closes the signal-before-poll race. Idle service
// consumes no periodic timer and active children wake the parent via SIGCHLD.
static int notices[2];

static void notify(int sig)
{
    int saved = errno;
    if (sig != SIGCHLD) quitting = 1;
    char token = 1;
    (void)write(notices[1], &token, 1);
    errno = saved;
}

static void drainNotices(void)
{
    char buf[64];
    while (read(notices[0], buf, sizeof(buf)) > 0) {}
}

static int64_t nowMs(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now)) return -1;
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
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

// The boot-complete trigger also starts module loading. A valid request
// can arrive before probe and ueventd have created both character devices.
// Read metadata only. Do not touch the receiver or retain a pending request.
static int receiverReady(void)
{
    struct stat st;
    return !stat("/dev/ttyBCM", &st) && S_ISCHR(st.st_mode) &&
        !stat("/dev/bbd_control", &st) && S_ISCHR(st.st_mode) && recovered();
}

static int waitSession(pid_t child, int fd)
{
    // This bounds the entire handle, including cold start and recovery. The
    // independent 60s client limit and 63s shell watchdog remain in force.
    // lhd has 77s plus 1s kill grace; idle verification can add another 22s.
    const int64_t begin = nowMs();
    int status, closing = 0;
    for (;;) {
        if (quitting && !closing) {
            shutdown(fd, SHUT_RDWR);
            closing = 1;
        }
        pid_t result = waitpid(child, &status, WNOHANG);
        if (result == child) return !WIFEXITED(status) || WEXITSTATUS(status) != 0;
        if (result < 0) {
            if (errno == EINTR) continue;
            quitting = 1;
            return -1;
        }
        int64_t now = nowMs();
        int64_t remaining = 105000 - (now - begin);
        if (begin < 0 || now < 0 || remaining <= 0) break;
        struct pollfd event = {notices[0], POLLIN, 0};
        int n = poll(&event, 1, (int)remaining);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0 || event.revents != POLLIN) break;
        drainNotices();
    }
    // Last resort only after the recovery budget expires. The child creates
    // its own group before exec. Never signal the broker's process group.
    quitting = 1;
    shutdown(fd, SHUT_RDWR);
    if (getpgid(child) == child) kill(-child, SIGKILL);
    else kill(child, SIGKILL);
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    return -1;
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
    if (pipe(notices) || fcntl(notices[0], F_SETFL, O_NONBLOCK) ||
        fcntl(notices[1], F_SETFL, O_NONBLOCK)) return 3;
    action.sa_handler = notify;
    action.sa_flags = SA_NOCLDSTOP;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) || sigaction(SIGINT, &action, NULL) ||
        sigaction(SIGHUP, &action, NULL) || sigaction(SIGCHLD, &action, NULL)) return 3;
    multiSession = 1;
    int listener = arm();
    if (listener < 0) return 2;
    puts("receiver_broker=multi_armed");
    fflush(stdout);
    while (!quitting) {
        struct pollfd pending[] = {{listener, POLLIN, 0}, {notices[0], POLLIN, 0}};
        int n = poll(pending, 2, -1);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 || (pending[0].revents & ~POLLIN) || (pending[1].revents & ~POLLIN)) {
            close(listener);
            return 3;
        }
        if (pending[1].revents) drainNotices();
        if (quitting || !pending[0].revents) continue;
        int fd = accept4(listener, NULL, NULL, SOCK_CLOEXEC);
        if (fd < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (fd < 0) { close(listener); return 3; }
        int rate = brokerPeer(fd, LOCATION_UID) ? readStart(fd) : -1;
        if (rate < 0 || quitting) { close(fd); continue; }
        if (!receiverReady() || quitting) {
            // No child or hardware state to recover yet. Keep the listener
            // so the next explicit START can retry after driver discovery.
            Header unavailable = {ERROR_REPORT, 0};
            (void)send(fd, &unavailable, sizeof(unavailable), MSG_NOSIGNAL | MSG_DONTWAIT);
            close(fd);
            continue;
        }
        // Close admission completely while busy. Queued requests are
        // discarded; nothing received during cleanup may start a new fix.
        close(listener);
        printf("receiver_interval_ms=%d\n", rate);
        fflush(stdout);
        int failed = launch(fd, rate);
        // Even a successful shell exit cannot authorize another request
        // if its EXIT trap left the workdir, module refs or a wake lock.
        int safe = recovered();
        // Rearm before acknowledging STOP so an immediate retry can connect.
        listener = safe && !quitting ? arm() : -1;
        Header h = {failed || !safe ? ERROR_REPORT : STOPPED, 0};
        (void)send(fd, &h, sizeof(h), MSG_NOSIGNAL | MSG_DONTWAIT);
        close(fd);
        if (!safe) return 4;
        if (failed < 0) return 5;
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
