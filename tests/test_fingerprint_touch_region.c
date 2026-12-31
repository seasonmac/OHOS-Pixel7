// Offline syscall fault injection. No hardware or biometric input.
#include <assert.h>
#include <stdarg.h>
#include "../tools/fingerprint/touch/region.c"

static int writes, closed, failStage, failRestore, failClose, unplugged;
static const uint8_t inactive[32] = {7,0,0,0,0,0,0,0,184,1,0,0,77,6,0,0,128,2,0,0,21,7};
static const uint8_t blank[32] = {7};

int test_fcntl(int fd, int cmd, ...)
{
    assert(fd == 42);
    return cmd == F_GETFL ? O_RDWR : FD_CLOEXEC;
}

int test_fstat(int fd, struct stat *st)
{
    assert(fd == 42);
    *st = (struct stat){ .st_mode = S_IFCHR };
    return 0;
}

int test_lstat(const char *path, struct stat *st)
{
    assert(!strcmp(path, "/dev/fth_fd"));
    return test_fstat(42, st);
}

int test_ioctl(int fd, unsigned long command, ...)
{
    assert(fd == 42 && !closed);
    va_list args;
    va_start(args, command);
    int rc = 0;
    switch (command) {
    case 109:
        *va_arg(args, uint32_t *) = 7;
        break;
    case 116:
        *va_arg(args, uint8_t *) = !unplugged;
        break;
    case 117:
        assert(!memcmp(va_arg(args, const struct FthRegionV7 *), writes ? blank : inactive, 32));
        rc = (writes++ ? failRestore : failStage) ? -1 : 0;
        break;
    default:
        assert(0);
    }
    va_end(args);
    return rc;
}

int test_close(int fd)
{
    assert(fd == 42 && !closed);
    closed++;
    return failClose ? -1 : 0;
}

static void check(const struct FthRegionV7 *prior, int expected, int count)
{
    writes = closed = 0;
    assert(PantherCheckInactiveRegion(42, prior) == expected);
    assert(writes == count && closed == 1);
}

int main(void)
{
    struct FthRegionV7 previous = {.version = 7};
    struct FthRegionV7 invalid = PantherInactiveRegion();
    check(NULL, FTH_INVALID_BASELINE, 0);
    invalid.enabled = 1;
    check(&invalid, FTH_INVALID_BASELINE, 0);
    invalid.enabled = 0;
    invalid.left++;
    check(&invalid, FTH_INVALID_BASELINE, 0);
    unplugged = 1;
    check(&previous, FTH_QUERY_FAILED, 0);
    unplugged = 0;
    check(&previous, FTH_WRITES_ACCEPTED, 2);
    failStage = 1;
    check(&previous, FTH_STAGE_FAILED, 2);
    failRestore = 1;
    check(&previous, FTH_STAGE_FAILED | FTH_RESTORE_FAILED, 4);
    failStage = 0;
    failClose = 1;
    check(&previous, FTH_RESTORE_FAILED | FTH_CLOSE_FAILED, 4);
    return 0;
}
