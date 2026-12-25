// panther only. Opening goodix_fp resets the sensor and requests its IRQ.
// Do not issue sensor commands, register a recipient, or consume biometric data.
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#define GF_IOC_INIT _IOR('g', 0, uint8_t)

static int irq_present(void)
{
    FILE *file = fopen("/proc/interrupts", "r");
    if (!file) return -1;
    char line[1024];
    int present = 0;
    while (fgets(line, sizeof(line), file)) {
        size_t n = strlen(line);
        if (n >= 4 && !strcmp(line+n-4, " gf\n")) ++present;
    }
    fclose(file);
    return present;
}

static int goodix(void)
{
    if (irq_present() != 0) return 1;
    int fd = open("/dev/goodix_fp", O_RDONLY|O_NONBLOCK|O_CLOEXEC);
    if (fd < 0) { perror("goodix_fp"); return 2; }
    uint8_t route = 0;
    int init = ioctl(fd, GF_IOC_INIT, &route);
    int during = irq_present();
    int nl = -1;
    if (init == 0 && route == 25)
        nl = socket(AF_NETLINK, SOCK_RAW|SOCK_CLOEXEC, route);
    if (nl >= 0) close(nl);
    else if (route == 25) perror("netlink");
    int released = close(fd);
    int after = irq_present();
    printf("goodix init=%d route=%u socket=%d irq=%d released=%d after=%d\n",
        init, route, nl >= 0, during, released, after);
    return init || route != 25 || nl < 0 || during != 1 || released || after;
}

static int bcm(void)
{
    // Check the kernel's embedded patch file, not the receiver stream.
    int patch = open("/dev/bbd_patch", O_RDONLY|O_CLOEXEC);
    if (patch < 0) { perror("bbd_patch"); return 3; }
    uint8_t b[5];
    ssize_t n = read(patch,b,sizeof(b));
    if (close(patch) || n < 0) return 4;
    int fd = open("/dev/ttyBCM", O_RDONLY|O_CLOEXEC|O_NONBLOCK);
    if (fd < 0) { perror("ttyBCM"); return 5; }
    struct pollfd f = {.fd=fd, .events=POLLIN};
    int ready = poll(&f,1,250);
    int released = close(fd);
    printf("bcm patch=%s poll=%d events=%d released=%d\n",
        !n ? "empty" : (n==5 && !memcmp(b,"mock",5)) ? "placeholder" : "present",
        ready, f.revents, released);
    return ready < 0 || (f.revents & (POLLERR|POLLNVAL|POLLHUP)) || released;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 6;
    alarm(5);
    if (!strcmp(argv[1],"goodix")) return goodix();
    if (!strcmp(argv[1],"bcm")) return bcm();
    return 7;
}
