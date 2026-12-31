// Read-only aggregate of installed code. Never print package names or digests.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <linux/fsverity.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

struct counters {
    unsigned measured, plain, failed;
};
static struct counters hap, other;
static unsigned inaccessible;

static int inspect(const char *path, const struct stat *st, int type, struct FTW *entry)
{
    if (type == FTW_NS || type == FTW_DNR) {
        inaccessible++;
        return 0;
    }
    if (type != FTW_F || !S_ISREG(st->st_mode))
        return 0;
    const char *ext = strrchr(path + entry->base, '.');
    if (!ext)
        return 0;
    struct counters *count;
    if (!strcmp(ext, ".hap"))
        count = &hap;
    else if (!strcmp(ext, ".so") || !strcmp(ext, ".abc") ||
             !strcmp(ext, ".an") || !strcmp(ext, ".hsp"))
        count = &other;
    else
        return 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        count->failed++;
        return 0;
    }
    _Alignas(struct fsverity_digest) unsigned char buf[sizeof(struct fsverity_digest) + 64] = {0};
    struct fsverity_digest *digest = (struct fsverity_digest *)buf;
    digest->digest_size = 64;
    int rc = ioctl(fd, FS_IOC_MEASURE_VERITY, digest);
    if (rc == 0 && digest->digest_size && digest->digest_size <= 64)
        count->measured++;
    else if (rc < 0 && errno == ENODATA)
        count->plain++;
    else
        count->failed++;
    close(fd);
    return 0;
}

int main(void)
{
    int rc = nftw("/data/app/el1/bundle/public", inspect, 16, FTW_PHYS | FTW_MOUNT);
    printf("hap measured=%u plain=%u failed=%u\n", hap.measured, hap.plain, hap.failed);
    printf("other measured=%u plain=%u failed=%u\n", other.measured, other.plain, other.failed);
    printf("walk=%d inaccessible=%u\n", rc, inaccessible);
    return rc || inaccessible || hap.failed || other.failed || !(hap.measured + hap.plain);
}
