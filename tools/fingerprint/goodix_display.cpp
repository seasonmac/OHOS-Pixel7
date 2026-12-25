// Android side. Only CP3A display queries. No session, HAL initialization or TEE.
#include <cerrno>
#include <cstdint>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef PANTHER_PANEL
#include "panel_reader.h"
namespace goodix {
struct HalUtils {
    static uint32_t getDisplayRefreshRate();
    static uint32_t getDisplayOpRate();
    static uint32_t getDisplayHbmMode();
};
}
#endif
namespace goodix {
int getDisplayType();
}

int main(int argc, char **)
{
    if (argc != 1 || getuid() != 1000 || getgid() != 1000 || getgroups(0, nullptr) != 0) return 2;
    const char *excluded[] = {"/data", "/proc", "/mnt", "/dev/goodix_fp", "/dev/trusty-ipc-dev0",
        "/dev/dma_heap/system", "/dev/block", "/dev/input", "/dev/fth_fd", "/dev/binder",
        "/dev/vndbinder", "/dev/sg1",
#ifdef PANTHER_PANEL
        "/sys/class/backlight/panel0-backlight/local_hbm_mode", "/sys/class/backlight/panel0-backlight/device"
#else
        "/sys/class"
#endif
    };
    for (auto path : excluded) {
        struct stat st{};
        if (!lstat(path, &st) || errno != ENOENT) return 3;
    }
    const int32_t type = goodix::getDisplayType();
    if (type <= 0) return 4;
#ifdef PANTHER_PANEL
    using H = goodix::HalUtils;
    panel_snapshot data{type, H::getDisplayRefreshRate(), H::getDisplayOpRate(), H::getDisplayHbmMode()};
    if (panel_check(&data)) return 6;
    return send(3, &data, sizeof(data), MSG_NOSIGNAL) == sizeof(data) ? 0 : 5;
#else
    return send(3, &type, sizeof(type), MSG_NOSIGNAL) == sizeof(type) ? 0 : 5;
#endif
}
