// Stock version and optional device connection bit only. No event reads or configuration.
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>
#include "fth_profile.h"

_Static_assert(FTH_VERSION_QUERY == 109 && FTH_VERSION == 7, "unsupported touch handler ABI");
_Static_assert(FTH_SCALE_DEFAULT == 1 && FTH_DISPLAY_SELECTOR == 7, "unverified panel");

int main(int argc, char **argv)
{
#ifdef FTH_STATUS_ONLY
    _Static_assert(FTH_STATUS_QUERY == 116, "unsupported FTH status");
    if (argc != 2 || strcmp(argv[1], "status")) return 2;
#else
    if (argc != 2 || strcmp(argv[1], "version")) return 2;
#endif
    int fd = open("/dev/fth_fd", O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) { perror("FTH open"); return 3; }
    struct stat st;
    if (fstat(fd, &st) || !S_ISCHR(st.st_mode)) { close(fd); return 4; }
    uint32_t version = 0;
    int rc = ioctl(fd, FTH_VERSION_QUERY, &version);
    int error = rc ? errno : 0;
#ifdef FTH_STATUS_ONLY
    // This is a device connection bit, not event state or enable status.
    uint8_t connected = UINT8_MAX;
    int status = rc || version != FTH_VERSION ? -1 : ioctl(fd, FTH_STATUS_QUERY, &connected);
#endif
    if (close(fd)) return 5;
    printf("fth_query_rc=%d errno=%d version=%u\n", rc, error, version);
    if (rc || version != FTH_VERSION) return 6;
    printf("cp3a_default_region=%d,%d,%d,%d scale=%d\n",
        FTH_CENTER_X-FTH_RADIUS, FTH_CENTER_Y-FTH_RADIUS,
        FTH_CENTER_X+FTH_RADIUS, FTH_CENTER_Y+FTH_RADIUS, FTH_SCALE_DEFAULT);
    puts("FTH_VERSION_OK");
#ifdef FTH_STATUS_ONLY
    printf("fth_status_rc=%d input_connected=%u\n", status, (unsigned)connected);
    if (status || connected != 1) return 7;
    puts("FTH_STATUS_OK");
#endif
    return 0;
}
