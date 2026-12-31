#pragma once
#include <string.h>
#include "display_sensor.h"
#include "cp3a_geometry.h"

static inline int assign_display_geometry(int32_t selector, struct panther_sensor_info *out)
{
    memset(out, 0, sizeof(*out));
    out->selector = -1;
    if (selector != CP3A_PANTHER_SELECTOR || sizeof(CP3A_WIDGET_INFO) > sizeof(out->sensor_info))
        return -1;
    out->selector = selector;
    memcpy(out->sensor_info, CP3A_WIDGET_INFO, sizeof(CP3A_WIDGET_INFO));
    return 0;
}
