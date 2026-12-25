#pragma once
#include "policy.h"
#include "../panel_reader.h"
#include <sys/ioctl.h>
#include <drm/drm.h>
#include <ctime>

namespace panther::spot {
inline int64_t now()
{
    timespec ts{};
    if (clock_gettime(CLOCK_BOOTTIME, &ts)) return -1;
    return ts.tv_sec * 1000LL + ts.tv_nsec / 1000000;
}
inline bool text(const char *path, char *buf, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return false;
    ssize_t n = read(fd, buf, size);
    if (close(fd) || n <= 0 || size_t(n) >= size || memchr(buf, 0, n)) return false;
    buf[n] = 0;
    return true;
}
constexpr char ModePath[] = PANEL_BACKLIGHT "local_hbm_mode";
struct Panel {
    int drm = -1;
    uint32_t id = 0;
    ~Panel() { if (drm >= 0) close(drm); }
    bool connect()
    {
        char model[64]{};
        if (!text("/sys/devices/platform/exynos-drm/primary-panel/panel_name", model, sizeof(model)) ||
            strcmp(model, "sdc-s6e3fc3-p10\n")) return false;
        drm = open("/dev/dri/card0", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (drm < 0) return false;
        uint32_t ids[16]{};
        drm_mode_card_res r{};
        r.crtc_id_ptr = reinterpret_cast<uintptr_t>(ids);
        r.count_crtcs = 16;
        if (ioctl(drm, DRM_IOCTL_MODE_GETRESOURCES, &r) || r.count_crtcs > 16) return false;
        for (uint32_t i = 0; i < r.count_crtcs; ++i) {
            drm_mode_crtc c{};
            c.crtc_id = ids[i];
            if (ioctl(drm, DRM_IOCTL_MODE_GETCRTC, &c)) return false;
            if (!c.mode_valid || c.mode.hdisplay != 1080 || c.mode.vdisplay != 2400) continue;
            if (id) return false;
            id = c.crtc_id;
        }
        return id != 0;
    }
    bool sample(Snapshot &s) const
    {
        drm_crtc_get_sequence g{};
        g.crtc_id = id;
        if (!text(PANEL_BACKLIGHT "state", s.state, sizeof(s.state)) ||
            panel_read(PANEL_OP_HZ, 0, &s.op) || panel_read(PANEL_BACKLIGHT "hbm_mode", 0, &s.global) ||
            panel_read(PANEL_BACKLIGHT "local_hbm_max_timeout", 0, &s.timeout) ||
            panel_read(ModePath, 0, &s.local) || ioctl(drm, DRM_IOCTL_CRTC_GET_SEQUENCE, &g) || !g.active)
            return false;
        s.sequence = g.sequence;
        s.timestamp = g.sequence_ns;
        return eligible(s);
    }
};
}
