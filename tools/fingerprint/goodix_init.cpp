// CP3A only. No session, user, callback, enrolment or auth entry point.
#include <cerrno>
#include <cstdio>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

namespace goodix {
int getDisplayType();
class Thread {
public:
    bool join();
};
class alignas(8) HalContextExt {
public:
    unsigned char pre[328];
    Thread *finish;
    unsigned char tail[40];
    HalContextExt();
    ~HalContextExt();
    int init();
};
static_assert(sizeof(HalContextExt) == 376 && __builtin_offsetof(HalContextExt, finish) == 328);
}

static bool confined()
{
    struct rlimit limit{};
    if (getuid() != 1000 || getgid() != 1000 || getrlimit(RLIMIT_NOFILE, &limit) ||
        limit.rlim_max != 256 || limit.rlim_cur != 256) return false;
    const char *excluded[] = {"/data", "/mnt", "/proc", "/dev/block", "/dev/input",
        "/dev/fth_fd", "/dev/binder", "/dev/vndbinder", "/dev/sg1", "/sys/class"};
    for (auto path : excluded) {
        struct stat st{};
        if (!lstat(path, &st) || errno != ENOENT) return false;
    }
    return true;
}

static bool handles(unsigned expected)
{
    struct stat dev{}, ipc{};
    if (stat("/dev/goodix_fp", &dev) || stat("/dev/trusty-ipc-dev0", &ipc) ||
        !S_ISCHR(dev.st_mode) || !S_ISCHR(ipc.st_mode) || dev.st_rdev == ipc.st_rdev) return false;
    unsigned devices = 0, channels = 0;
    for (int fd = 0; fd < 256; ++fd) {
        struct stat st{};
        if (fstat(fd, &st)) {
            if (errno != EBADF) return false;
            continue;
        }
        if (!S_ISCHR(st.st_mode)) continue;
        devices += st.st_rdev == dev.st_rdev;
        channels += st.st_rdev == ipc.st_rdev;
    }
    return devices == expected && channels == expected;
}

int main(int argc, char **)
{
    if (argc != 1 || !confined() || !handles(0)) return 2;
    bool ok;
    {
        goodix::HalContextExt context;
        int rc = context.init();
        ok = !rc && context.finish && context.finish->join() && handles(1);
        dprintf(3, "hal_init=%d ready=%d\n", rc, static_cast<int>(ok));
        // Query only the board/panel selector. getSensorLocation would
        // also configure a touch handler, outside this probe's scope.
        if (ok) dprintf(3, "hal_display_type=%d\n", goodix::getDisplayType());
        // Normal object release. No explicit remove ioctl or TA shutdown.
    }
    bool released = handles(0);
    dprintf(3, "hal_released=%d\n", static_cast<int>(released));
    return ok && released ? 0 : 3;
}
