#include "region.h"
#include "fth_profile.h"
#include <fcntl.h>
#include <stddef.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

_Static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "need native little endian");
_Static_assert(FTH_VERSION == 7 && FTH_VERSION_QUERY == 109 && FTH_STATUS_QUERY == 116 &&
    FTH_CONFIGURE_COMMAND == 117, "unexpected FTH ABI");
_Static_assert(FTH_DISPLAY_SELECTOR == 7 && FTH_SCALE_DEFAULT == 1, "unsupported display");
_Static_assert(sizeof(struct FthRegionV7) == 32 && offsetof(struct FthRegionV7, enabled) == 4 &&
    offsetof(struct FthRegionV7, left) == 8 && offsetof(struct FthRegionV7, tail) == 24, "V7 layout");

struct FthRegionV7 PantherInactiveRegion(void)
{
    return (struct FthRegionV7) {
        .version = FTH_VERSION,
        .left = FTH_CENTER_X - FTH_RADIUS,
        .top = FTH_CENTER_Y - FTH_RADIUS,
        .right = FTH_CENTER_X + FTH_RADIUS,
        .bottom = FTH_CENTER_Y + FTH_RADIUS
    };
}

static int IsFth(int fd)
{
    struct stat opened, node;
    int flags = fcntl(fd, F_GETFL);
    return flags >= 0 && (flags & O_ACCMODE) == O_RDWR &&
        fcntl(fd, F_GETFD) == FD_CLOEXEC && fstat(fd, &opened) == 0 && S_ISCHR(opened.st_mode) &&
        lstat("/dev/fth_fd", &node) == 0 && S_ISCHR(node.st_mode) &&
        opened.st_dev == node.st_dev && opened.st_ino == node.st_ino && opened.st_rdev == node.st_rdev;
}

static int CheckRegion(int fd, const struct FthRegionV7 *previous)
{
    const struct FthRegionV7 blank = { .version = FTH_VERSION };
    const struct FthRegionV7 region = PantherInactiveRegion();
    // Never forward caller-provided bytes. Neither packet enables reporting.
    if (!previous) return FTH_INVALID_BASELINE;
    const struct FthRegionV7 *restore;
    if (memcmp(previous, &blank, sizeof(blank)) == 0) restore = &blank;
    else if (memcmp(previous, &region, sizeof(region)) == 0) restore = &region;
    else return FTH_INVALID_BASELINE;

    if (!IsFth(fd)) return FTH_INVALID_DEVICE;
    uint32_t version = 0;
    uint8_t connected = 0;
    if (ioctl(fd, FTH_VERSION_QUERY, &version) || version != FTH_VERSION ||
        ioctl(fd, FTH_STATUS_QUERY, &connected) || connected != 1) return FTH_QUERY_FAILED;

    // Even a failed copy_from_user can have changed part of the live struct.
    int status = ioctl(fd, FTH_CONFIGURE_COMMAND, &region) ? FTH_STAGE_FAILED : 0;
    for (int i = 0; i < 3; ++i) {
        if (!ioctl(fd, FTH_CONFIGURE_COMMAND, restore)) return status;
    }
    return status | FTH_RESTORE_FAILED;
}

int PantherCheckInactiveRegion(int ownedFd, const struct FthRegionV7 *previous)
{
    if (ownedFd < 0) return FTH_INVALID_DEVICE;
    int status = CheckRegion(ownedFd, previous);
    if (close(ownedFd)) status |= FTH_CLOSE_FAILED;
    return status;
}
