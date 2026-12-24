// Check a fresh TCP handshake to the app endpoint over wlan0. No HTTP or media data.
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <stdio.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

static long long micros(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

int main(void)
{
    alarm(8);
    struct addrinfo hint = {.ai_family = AF_INET, .ai_socktype = SOCK_STREAM};
    struct addrinfo *list = NULL;
    long long start = micros();
    int rc = getaddrinfo("api.bilibili.com", "443", &hint, &list);
    if (rc || !list) {
        printf("dns_error %d\n", rc);
        return 1;
    }
    long long dns = micros();
    int fd = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
    if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_BINDTODEVICE, "wlan0", sizeof("wlan0"))) {
        printf("bind_error %d\n", errno);
        return 2;
    }
    rc = connect(fd, list->ai_addr, list->ai_addrlen);
    int err = rc ? errno : 0;
    if (err == EINPROGRESS) {
        struct pollfd p = {.fd=fd, .events=POLLOUT};
        socklen_t size = sizeof(err);
        rc = poll(&p, 1, 2500);
        if (rc == 0) err = ETIMEDOUT;
        else if (rc < 0 || getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &size)) err = errno;
    }
    struct sockaddr_in peer;
    socklen_t len = sizeof(peer);
    if (!err && getpeername(fd, (struct sockaddr *)&peer, &len)) err = errno;
    printf("dns_us=%lld tcp_us=%lld error=%d\n", dns-start, micros()-dns, err);
    close(fd);
    freeaddrinfo(list);
    return err != 0;
}
