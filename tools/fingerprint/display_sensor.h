#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct panther_sensor_info {
    int32_t selector;
    char sensor_info[256];
};

// OHOS-only private, single-threaded helper. The caller retains the verified
// CP3A staging directory fd. Only the child changes directory. No input for
// a user, template or selector. Returns 0 for an observed Panther panel.
int panther_read_sensor_info(int directory, struct panther_sensor_info *out);

#ifdef __cplusplus
}
#endif
