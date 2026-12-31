// CP3A ARM64 only. The build and transfer scripts pin the proprietary library.
// Use the vendor's own version getter. No RPC buffers or authentication APIs.
#include <cerrno>
#include <cstdio>
#include <dirent.h>
#include <sys/stat.h>
#include <string>
#include <unistd.h>

// Minimal C++ ABI declarations for this one stock ELF. HalContext owns the
// Device and CaEntry allocated by its init sequence and destroys both in D1.
namespace goodix {
class HalContext;
class alignas(8) Device {
    unsigned char reserved[160];
public:
    explicit Device(HalContext *);
    int open();
    int controlSpiClock(unsigned char);
};
class alignas(8) CaEntry {
    unsigned char reserved[16];
public:
    CaEntry();
    int startTap(bool);
};
class alignas(8) HalContext {
public:
    unsigned char pre[32];
    Device *device;
    unsigned char gap[8];
    CaEntry *client;
    unsigned char tail[320];
    HalContext();
    ~HalContext();
    void getTaVersion();
    static std::string mTaVersion;
};
static_assert(sizeof(HalContext) == 376 && sizeof(std::string) == 24);
static_assert(__builtin_offsetof(HalContext, device) == 32 && __builtin_offsetof(HalContext, client) == 48);
}

// Count this process's actual character device handles by major/minor only.
// No data is read from either device. Failure to inspect is a failed probe.
static bool handles(const char *phase, unsigned expected)
{
    struct stat gf{}, ipc{};
    if (stat("/dev/goodix_fp", &gf) || stat("/dev/trusty-ipc-dev0", &ipc) ||
        !S_ISCHR(gf.st_mode) || !S_ISCHR(ipc.st_mode) || gf.st_rdev == ipc.st_rdev) return false;
    DIR *dir = opendir("/proc/self/fd");
    if (!dir) return false;
    unsigned devices = 0, channels = 0;
    bool ok = true;
    for (;;) {
        errno = 0;
        dirent *entry = readdir(dir);
        if (!entry) {
            ok = !errno;
            break;
        }
        if (entry->d_name[0] == '.') continue;
        struct stat st{};
        if (fstatat(dirfd(dir), entry->d_name, &st, 0)) {
            ok = false;
            break;
        }
        if (!S_ISCHR(st.st_mode)) continue;
        devices += st.st_rdev == gf.st_rdev;
        channels += st.st_rdev == ipc.st_rdev;
    }
    if (closedir(dir)) ok = false;
    printf("fd_phase=%s goodix=%u trusty=%u scan=%d\n", phase, devices, channels, ok);
    return ok && devices == expected && channels == expected;
}

static bool query()
{
    using namespace goodix;
    HalContext ctx;
    if (ctx.device || ctx.client || !HalContext::mTaVersion.empty()) return false;
    ctx.device = new Device(&ctx);
    int opened = ctx.device->open();
    printf("device_open=%d\n", opened);
    if (opened) return false;
    ctx.client = new CaEntry();
    int clock = ctx.device->controlSpiClock(1);
    printf("spi_clock=%d\n", clock);
    if (clock) return false;
    int start = ctx.client->startTap(false);
    int off = ctx.device->controlSpiClock(0);
    printf("ca_start=%d clock_release=%d\n", start, off);
    if (start || off || !handles("connected", 1)) return false;

    // getTaVersion manages its own SPI clock and updates mTaVersion on success.
    ctx.getTaVersion();
    const auto &s = HalContext::mTaVersion;
    const size_t len = s.size();
    bool valid = len >= 1 && len <= 31;
    for (size_t i = 0; valid && i < len; ++i)
        valid = s[i] >= ' ' && s[i] <= '~';
    if (valid) printf("ta_version=%.*s\n", static_cast<int>(len), s.data());
    else puts("ta_version_unavailable");
    // Drop only our client and driver handles via the vendor destructor.
    // Do not request a TA exit or remove the shared fingerprint device.
    return valid;
}

int main(int argc, char **)
{
    if (argc != 1) return 2;
    setbuf(stdout, nullptr);
    unsigned previous = alarm(45);
    if (previous && previous < 45) alarm(previous);
    if (!handles("before", 0)) return 3;
    bool ok = query();
    if (!handles("released", 0)) return 4;
    if (ok) puts("GOODIX_VERSION_OK");
    return ok ? 0 : 3;
}
