// Measure the system resolver (including cache hits), without connecting to the host.
#include <netdb.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include "route.h"
#endif

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
#ifdef __linux__
    if (!strcmp(argv[1], "--wlan-gateway")) {
        alarm(3);
        return wlan_gateway();
    }
#endif
    struct timespec begin, end;
    struct addrinfo hints = { .ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM };
    struct addrinfo *result = NULL;
    alarm(8);
    if (clock_gettime(CLOCK_MONOTONIC, &begin)) return 3;
    int rc = getaddrinfo(argv[1], NULL, &hints, &result);
    if (clock_gettime(CLOCK_MONOTONIC, &end)) return 3;
    alarm(0);
    int v4 = 0, v6 = 0;
    for (struct addrinfo *r = result; r; r = r->ai_next) {
        v4 += r->ai_family == AF_INET;
        v6 += r->ai_family == AF_INET6;
    }
    if (result) freeaddrinfo(result);
    long long us = (end.tv_sec - begin.tv_sec) * 1000000LL + (end.tv_nsec - begin.tv_nsec) / 1000;
    printf("RESOLVE %d %d %d %lld\n", rc, v4, v6, us);
    return 0;
}
