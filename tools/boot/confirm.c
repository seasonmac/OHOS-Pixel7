// Pixel 7 r2 only. Google Pixel DevInfo v3.15, see docs/validation/boot-r2.md.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

enum { SIZE = 128, SLOT_A = 48, SUCCESS = 2, ACTIVE = 4, FASTBOOT_OK = 8 };

static int plan(unsigned char *data)
{
    const unsigned char header[] = {'D','E','V','I',3,0,15,0};
    if (memcmp(data, header, sizeof(header)) || data[SLOT_A] > 3 ||
        (data[49] & ~(SUCCESS | FASTBOOT_OK)) != ACTIVE || data[50] || data[51] ||
        data[52] != 2 || data[53] != 3 || data[54] || data[55])
        return -1;
    if (data[49] & SUCCESS)
        return 0;
    if (data[48] != 2 || data[49] != ACTIVE)
        return -1;
    data[49] |= SUCCESS;
    return 1;
}

#ifndef TEST_PLAN
static int snapshot(int fd, unsigned char *data)
{
    return pread(fd, data, SIZE, 0) == SIZE ? 0 : -1;
}

int main(int argc, char **argv)
{
    const int confirm = argc == 3 && !strcmp(argv[1], "--confirm");
    if (!confirm && (argc != 2 || strcmp(argv[1], "--check")))
        return 2;
    int fd = open("/dev/block/sdd1", (confirm ? O_RDWR | O_DSYNC : O_RDONLY) |
                  O_NOFOLLOW | O_CLOEXEC);
    struct stat st;
    unsigned char before[SIZE], after[SIZE], verify[SIZE];
    if (fd < 0 || fstat(fd, &st) || !S_ISBLK(st.st_mode) ||
        flock(fd, LOCK_EX | LOCK_NB) || snapshot(fd, before))
        return 3;
    memcpy(after, before, SIZE);
    int change = plan(after);
    printf("retry=%u active=%u successful=%u plan=%d\n", before[48],
           !!(before[49] & ACTIVE), !!(before[49] & SUCCESS), change);
    if (change < 0)
        return 4;
    if (!confirm || !change)
        return 0;
    int saved = open(argv[2], O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (saved < 0 || fstat(saved, &st) || !S_ISREG(st.st_mode) || st.st_size != SIZE ||
        snapshot(saved, verify) || memcmp(verify, before, SIZE))
        return 5;
    close(saved);
    if (snapshot(fd, verify) || memcmp(verify, before, SIZE))
        return 6;
    if (pwrite(fd, after + 49, 1, 49) != 1 || fsync(fd) || snapshot(fd, verify) ||
        memcmp(verify, after, SIZE) || plan(verify) != 0) {
        perror("confirm failed, inspect state before retry");
        return 7;
    }
    puts("confirmed A; readback matches exactly");
    return close(fd) ? 8 : 0;
}
#endif
