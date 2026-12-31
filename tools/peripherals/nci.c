// ST21NFC NCI 2.x control-plane probe. No RF discovery. Default mode sends no configuration writes.
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

static long millis(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000L + t.tv_nsec / 1000000;
}

static int receive(int fd, uint8_t *buf)
{
    long start = millis();
    for (;;) {
        int ready = ioctl(fd, _IOR(0xea, 1, unsigned int), 0);
        if (ready < 0) { perror("wakeup"); return -1; }
        if (ready) break;
        if (millis() - start >= 1500) { puts("timeout"); return -1; }
        usleep(1000);
    }
    ssize_t n = read(fd, buf, 3);
    if (n != 3) { printf("header=%zd errno=%d\n", n, errno); return -1; }
    printf("mt=%02x op=%02x len=%u wait_ms=%ld\n", buf[0], buf[1], buf[2], millis()-start);
    if (!buf[2]) return -1;
    n = read(fd, buf+3, buf[2]);
    if (n != buf[2]) { printf("body=%zd errno=%d\n", n, errno); return -1; }
    return 0;
}

static int packet(int fd, uint8_t *buf, unsigned type, unsigned op, unsigned min)
{
    for (unsigned i = 0; i < 5; ++i) {
        if (receive(fd, buf)) return -1;
        // CORE_CONN_CREDITS_NTF may precede the next command response.
        if (buf[0] == 0x60 && buf[1] == 6 && buf[2] == 1 + 2 * buf[3]) continue;
        // ST asynchronous notification has variable length. No payload logging.
        if (buf[0] == 0x6f && buf[1] == 2) continue;
        return buf[0] == type && buf[1] == op && buf[2] >= min ? 0 : -1;
    }
    return -1;
}

static int reset(int fd, uint8_t *buf)
{
    // CORE_RESET with Keep Configuration.
    const uint8_t keep[] = {0x20, 0, 1, 0};
    if (write(fd, keep, sizeof keep) != sizeof keep ||
        packet(fd, buf, 0x40, 0, 1) || buf[3] != 0 ||
        packet(fd, buf, 0x60, 0, 5)) return -1;
    printf("reset trigger=%u config=%u version=%02x\n",buf[3],buf[4],buf[5]);
    if (buf[3] != 2 || buf[4] > 1 || buf[5] != 0x20 || buf[2] != 5 + buf[7]) return -1;
    return buf[4];
}

static int initialize(int fd, uint8_t *buf, long start)
{
    const uint8_t init[] = {0x20, 1, 2, 0, 0};
    if (write(fd, init, sizeof init) != sizeof init || packet(fd, buf, 0x40, 1, 14)) return -1;
    printf("init status=%u interfaces=%u elapsed_ms=%ld\n",buf[3],buf[16],millis()-start);
    if (buf[3] || !buf[16]) return -1;
    unsigned pos = 17, end = 3 + buf[2];
    for (unsigned i = 0; i < buf[16]; ++i) {
        if (pos + 2 > end) return -1;
        printf("interface=%02x extensions=%u\n", buf[pos], buf[pos+1]);
        pos += 2 + buf[pos+1];
    }
    return pos == end ? 0 : -1;
}

#ifdef TEST_DURATION
#include "../../ports/phone/nfc/duration.h"

static int exchange(int fd, const uint8_t *cmd, size_t count, uint8_t *rsp)
{
    return write(fd, cmd, count) == (ssize_t)count ? packet(fd, rsp, 0x40, cmd[1], 1) : -1;
}

static int check_duration(int fd, uint8_t *buf, long start)
{
    uint16_t original, observed;
    if (initialize(fd, buf, start) || get_duration(fd, exchange, &original)) return 8;
    printf("original_ms=%u\n", original);
    if (original > 60000) return 8;
    uint16_t target = original + 10;
    int ok = ensure_duration(fd, exchange, target) == 1;
    printf("test_ms=%u verified=%d\n", target, ok);
    if (ok) {
        start = millis();
        int cleared = reset(fd, buf);
        ok = cleared >= 0 && !initialize(fd, buf, start) && !get_duration(fd, exchange, &observed);
        if (ok) {
            start = millis();
            int changed = ensure_duration(fd, exchange, target);
            printf("after_reset_ms=%u replay=%d elapsed_ms=%ld\n", observed, changed, millis()-start);
            ok = changed == (observed != target) && ensure_duration(fd, exchange, target) == 0;
        }
    }
    int restored = ensure_duration(fd, exchange, original);
    if (restored < 0 || get_duration(fd, exchange, &observed) || observed != original) {
        puts("restore failed");
        return 9;
    }
    printf("restored_ms=%u\n", observed);
    if (reset(fd, buf) < 0 || !ok) return 10;
    puts("DURATION_OK");
    return 0;
}
#endif

int main(void)
{
    setbuf(stdout, NULL);
    alarm(12);
    int fd = open("/dev/st21nfc", O_RDWR | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) { perror("open"); return 1; }
    uint8_t buf[258];
    long start = millis();
    if (ioctl(fd, _IOR(0xea, 2, unsigned int), 0) < 0) { perror("pulse"); return 2; }
    if (packet(fd, buf, 0x60, 0, 5)) return 3;
    printf("boot trigger=%u version=%02x\n", buf[3], buf[5]);
    if (buf[5] != 0x20 || buf[3] != 1 || buf[2] != 5 + buf[7]) return 4;
#ifdef TEST_DURATION
    int rc = check_duration(fd, buf, start);
    return close(fd) ? 6 : rc;
#else
    int cleared = 0;
    for (int i = 0; i < 2; ++i) {
        int status = initialize(fd, buf, start);
        start = millis();
        int config = reset(fd, buf);
        if (config < 0 || status) return 5;
        cleared += config;
    }
    if (close(fd)) return 6;
    puts("INIT_OK");
    printf("config_resets=%d\n", cleared);
    return cleared ? 7 : 0;
#endif
}
