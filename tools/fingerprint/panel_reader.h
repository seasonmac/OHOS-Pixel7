#pragma once
#include "panel_snapshot.h"
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

// CP3A returns zero on parse failure, which is also a valid HBM mode.
// Recheck the original sysfs strings independently at the HAL's uid.
static inline int panel_parse(const char *text, int state, uint32_t *out)
{
    if (state) {
        text = strchr(text, '@');
        if (!text) return -1;
        ++text;
    }
    uint32_t value = 0;
    if (*text < '0' || *text > '9') return -1;
    do {
        if (value > 100000) return -1;
        value = value * 10 + (*text++ - '0');
    } while (*text >= '0' && *text <= '9');
    if (state && !strncmp(text, "hz", 2)) text += 2;
    if (*text && strcmp(text, "\n")) return -1;
    *out = value;
    return 0;
}

static inline int panel_read(const char *path, int state, uint32_t *value)
{
    char text[33] = {};
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -1;
    ssize_t n = read(fd, text, sizeof(text)-1);
    if (close(fd) || n <= 0 || n >= 32 || memchr(text, 0, n)) return -1;
    return panel_parse(text, state, value);
}

static inline int panel_check(const struct panel_snapshot *s)
{
    uint32_t hz, op, hbm;
    return panel_read(PANEL_BACKLIGHT "state", 1, &hz) ||
        panel_read(PANEL_OP_HZ, 0, &op) ||
        panel_read(PANEL_BACKLIGHT "hbm_mode", 0, &hbm) ||
        !hz || !op || s->refresh != hz || s->op != op || s->hbm != hbm;
}
