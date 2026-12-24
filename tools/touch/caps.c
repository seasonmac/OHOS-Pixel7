// Inspect the physical touch controller's capabilities. No event reads or grabs.
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    int fd = open(argv[1], O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 3;
    char name[128] = {0};
    if (ioctl(fd, EVIOCGNAME(sizeof(name)), name) < 0 || strcmp(name, "fts_ts")) return 4;
    const int axes[] = {ABS_MT_SLOT, ABS_MT_TRACKING_ID, ABS_MT_POSITION_X, ABS_MT_POSITION_Y};
    const char *labels[] = {"slot", "tracking", "x", "y"};
    for (int i = 0; i < 4; ++i) {
        struct input_absinfo axis = {0};
        if (ioctl(fd, EVIOCGABS(axes[i]), &axis) || axis.maximum <= axis.minimum) return 5;
        printf("%s min=%d max=%d\n", labels[i], axis.minimum, axis.maximum);
        if (i == 0 && (axis.minimum != 0 || axis.maximum < 2)) return 6;
    }
    close(fd);
    return 0;
}
