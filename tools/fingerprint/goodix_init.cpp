// CP3A only. No session, user, callback, enrolment or auth entry point.
#include <cerrno>
#include <cstdio>
#include <cstdint>
#include <string>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

namespace goodix {
int getDisplayType();
class HalContext {
public:
    static std::string mHalVersion;
};
class Sensor {
public:
    // Only describe the first machine word of the vendor-owned object.
    const unsigned char *primary;
    bool isSensorUIReady();
};
extern const unsigned char sensorTable[] asm("_ZTVN6goodix16CustomizedSensorE");
class Thread {
public:
    bool join();
    bool isRunning();
};
class alignas(8) HalContextExt {
public:
    unsigned char pre[16];
    Sensor *sensor;
    unsigned char opaque[32];
    uint32_t family;
    unsigned char reserved[268];
    Thread *finish;
    unsigned char tail[40];
    HalContextExt();
    ~HalContextExt();
    int init();
};
static_assert(sizeof(std::string) == 24);
static_assert(__builtin_offsetof(HalContextExt, sensor) == 16 && __builtin_offsetof(HalContextExt, family) == 56);
static_assert(sizeof(HalContextExt) == 376 && __builtin_offsetof(HalContextExt, finish) == 328);
}

// CP3A HalContext::init passes +56 to SensorDetector::detectSensor and stores
// createSensor(this) at +16. Check the primary vtable before any sensor query.
// No template, user, serial number, image or device command is involved.
static bool inspectSensor(const goodix::HalContextExt &context)
{
    const auto &version = goodix::HalContext::mHalVersion;
    if (version.size() != 12 || version[0] != 'V') return false;
    for (size_t i = 1; i < version.size(); ++i) {
        if (i % 3 == 0 ? version[i] != '.' : (version[i] < '0' || version[i] > '9')) return false;
    }
    dprintf(3, "hal_version=%.*s\n", static_cast<int>(version.size()), version.data());
    bool matched = context.sensor && context.sensor->primary == goodix::sensorTable + 16;
    bool running = context.finish->isRunning();
    dprintf(3, "sensor_family=%u customized_sensor=%d init_thread_running=%d\n",
        context.family, static_cast<int>(matched), static_cast<int>(running));
    if (!matched || context.family != 3 || running) return false;
    bool ready = context.sensor->isSensorUIReady();
    dprintf(3, "sensor_ui_ready=%d\n", static_cast<int>(ready));
    return !ready;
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
        if (ok) ok = inspectSensor(context) && handles(1);
        // Read the board/panel selector. getSensorLocation would
        // also configure a touch handler, outside this probe's scope.
        if (ok) dprintf(3, "hal_display_type=%d\n", goodix::getDisplayType());
        // Normal object release. No explicit remove ioctl or TA shutdown.
    }
    bool released = handles(0);
    dprintf(3, "hal_released=%d\n", static_cast<int>(released));
    return ok && released ? 0 : 3;
}
