#pragma once
#include <stdint.h>
#define PANEL_BACKLIGHT "/sys/class/backlight/panel0-backlight/"
#define PANEL_OP_HZ "/sys/devices/platform/exynos-drm/primary-panel/op_hz"

struct panel_snapshot {
    int32_t selector;
    uint32_t refresh, op, hbm;
};
