// Loopback only. Serve the pinned test clip and truncate two consecutive HTTP responses.
#include <arpa/inet.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <strings.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static int listener(void)
{
    int s = socket(AF_INET, SOCK_STREAM, 0), one = 1;
    struct sockaddr_in addr = {.sin_family=AF_INET, .sin_port=htons(38137),
                               .sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    if (s < 0) return -1;
    if (setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one) ||
        bind(s, (struct sockaddr *)&addr, sizeof addr) || listen(s, 2)) {
        close(s);
        return -1;
    }
    return s;
}

int main(int argc, char **argv)
{
    int offline = argc == 2 && !strcmp(argv[1], "--offline");
    int outage = argc == 2 && !strcmp(argv[1], "--outage");
    int wlan = outage || (argc == 2 && !strcmp(argv[1], "--wlan"));
    int seek = argc == 2 && !strcmp(argv[1], "--seek");
    signal(SIGPIPE, SIG_IGN);
    alarm(55);
    setbuf(stdout, NULL);
    FILE *clip = fopen("clip.mp4", "rb");
    if (!clip || fseek(clip, 0, SEEK_END)) return 1;
    long total = ftell(clip);
    int s = listener();
    if (s < 0) return 2;
    printf("ready total=%ld\n", total);
    for (int i = 0; i < 8; ++i) {
        int c = accept(s, NULL, NULL);
        if (c < 0) return 3;
        char req[8192] = {0};
        size_t used = 0;
        while (used < sizeof(req)-1 && !strstr(req, "\r\n\r\n")) {
            ssize_t n = read(c, req+used, sizeof(req)-1-used);
            if (n <= 0) return 4;
            used += n;
        }
        if (strncmp(req, "GET /clip.mp4 HTTP/", 19) || !strstr(req, "\r\n\r\n")) return 5;
        long start = 0;
        char *line = strtok(req, "\r\n");
        while ((line = strtok(NULL, "\r\n"))) {
            if (!strncasecmp(line, "range: bytes=", 13)) start = strtol(line+13, NULL, 10);
        }
        if (start < 0 || start >= total || fseek(clip, start, SEEK_SET)) return 6;
        long end = start < 655360 ? 655360 : start < 1310720 ? 1310720 : total;
        if (seek) end = total;
        printf("request start=%ld end=%ld\n", start, end);
        if (wlan && start > 0) {
            while (access("online", F_OK)) usleep(20000);
            puts("resume");
        }
        dprintf(c, "HTTP/1.1 206 Partial Content\r\nContent-Type: video/mp4\r\n"
                "Accept-Ranges: bytes\r\nContent-Length: %ld\r\nContent-Range: bytes %ld-%ld/%ld\r\n"
                "Connection: close\r\n\r\n", total-start, start, total-1, total);
        char data[8192];
        for (long pos = start; pos < end;) {
            size_t n = end-pos > 8192 ? 8192 : (size_t)(end-pos);
            if (fread(data, 1, n, clip) != n || write(c, data, n) != (ssize_t)n) return 7;
            pos += n;
            usleep(30000);
        }
        if (wlan && start == 0) {
            puts("pause");
            while (access("down", F_OK)) usleep(20000);
        }
        if (outage && !start) {
            close(s);
            puts("listener down");
        }
        close(c);
        printf("closed offset=%ld\n", end);
        if (outage && !start) {
            while (access("online", F_OK)) usleep(20000);
            s = listener();
            if (s < 0) return 9;
            puts("listener up");
        }
        if (seek) continue;
        if (offline || end == total) return 0;
    }
    return 8;
}
