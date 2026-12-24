#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/input.h>
#include <sensors/vibrator.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

static long ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000L + ts.tv_nsec / 1000000;
}

static int state(void)
{
    char c;
    int fd = open("/sys/bus/i2c/devices/8-0043/default/vibe_state", O_RDONLY);
    if (fd < 0) return -1;
    int result = read(fd, &c, 1) == 1 ? c - '0' : -1;
    close(fd);
    return result;
}

static int observe(const char *path, long start)
{
    int previous = 0;
    long on = -1, off = -1;
    while (ms() - start < 550) {
        int value = state();
        if (value != 0 && value != 1) return 1;
        if (previous != value) {
            long elapsed = ms() - start;
            printf("%s ms=%ld state=%d\n", path, elapsed, value);
            if (value) {
                if (on >= 0) return 1;
                on = elapsed;
            } else off = elapsed;
            previous = value;
        }
        usleep(5000);
    }
    return on < 0 || off-on < 80 || off-on > 250 || previous != 0;
}

static int direct(int fd)
{
    struct ff_effect effect = {.type=FF_PERIODIC, .id=-1, .replay.length=160,
        .u.periodic={.waveform=FF_SINE, .period=6, .magnitude=48}};
    if (ioctl(fd, EVIOCSFF, &effect) < 0) { perror("upload"); return 1; }
    struct input_event play = {.type=EV_FF, .code=effect.id, .value=1};
    long start = ms();
    int failed = write(fd, &play, sizeof(play)) != sizeof(play) || observe("evdev", start);
    play.value = 0;
    if (write(fd, &play, sizeof(play)) != sizeof(play)) failed = 1;
    if (ioctl(fd, EVIOCRMFF, effect.id) < 0) { perror("erase"); failed = 1; }
    return failed;
}

int main(void)
{
    if (state() != 0) return 2;
    long start = ms();
    int rc = OH_Vibrator_PlayVibration(160, (Vibrator_Attribute){0, VIBRATOR_USAGE_TOUCH});
    printf("OH_Vibrator_PlayVibration rc=%d\n", rc);
    int api = observe("OHOS", start) || rc != 0;
    if (state() != 0) return 3;
    for (int i=0; i<32; ++i) {
        char path[64], name[128] = {0};
        snprintf(path, sizeof(path), "/dev/input/event%d", i);
        int fd = open(path, O_RDWR | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, EVIOCGNAME(sizeof(name)), name) > 0 && !strcmp(name, "cs40l26_input")) {
            int hw = direct(fd);
            close(fd);
            printf("OHOS=%s evdev=%s\n", api ? "FAIL":"PASS", hw ? "FAIL":"PASS");
            return api || hw;
        }
        close(fd);
    }
    return 4;
}
