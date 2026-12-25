// Android side. Only one CP3A export. No session, HAL initialization or TEE.
#include <cerrno>
#include <cstdint>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

namespace goodix {
int getDisplayType();
}

int main(int argc, char **)
{
    if (argc != 1 || getuid() != 1000 || getgid() != 1000 || getgroups(0, nullptr) != 0) return 2;
    const char *excluded[] = {"/data", "/proc", "/mnt", "/dev/goodix_fp", "/dev/trusty-ipc-dev0",
        "/dev/dma_heap/system", "/dev/block", "/dev/input", "/dev/fth_fd", "/dev/binder",
        "/dev/vndbinder", "/dev/sg1", "/sys/class"};
    for (auto path : excluded) {
        struct stat st{};
        if (!lstat(path, &st) || errno != ENOENT) return 3;
    }
    const int32_t type = goodix::getDisplayType();
    if (type <= 0) return 4;
    return send(3, &type, sizeof(type), MSG_NOSIGNAL) == sizeof(type) ? 0 : 5;
}
