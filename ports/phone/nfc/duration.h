#ifndef PANTHER_NFC_DURATION_H
#define PANTHER_NFC_DURATION_H

#include <stdint.h>
#include <stddef.h>

// NCI 2.x control commands for the idle, initialized controller. The owner
// serializes transactions and routes asynchronous notifications separately.
typedef int (*NciExchange)(int fd, const uint8_t *cmd, size_t count, uint8_t response[258]);

static int get_duration(int fd, NciExchange exchange, uint16_t *value)
{
    const uint8_t get[] = {0x20, 3, 2, 1, 0};
    uint8_t rsp[258];
    if (exchange(fd, get, sizeof get, rsp) || rsp[0] != 0x40 || rsp[1] != 3 ||
        rsp[2] != 6 || rsp[3] || rsp[4] != 1 || rsp[5] != 0 || rsp[6] != 2) return -1;
    *value = rsp[7] | ((uint16_t)rsp[8] << 8);
    return 0;
}

// Return 0 when already correct, 1 after a verified write, or -1 on failure.
// Never assume that CORE_RESET_NTF alone describes the current parameter.
static int ensure_duration(int fd, NciExchange exchange, uint16_t target)
{
    uint16_t current;
    if (get_duration(fd, exchange, &current)) return -1;
    if (current == target) return 0;
    const uint8_t set[] = {0x20, 2, 5, 1, 0, 2, (uint8_t)target, (uint8_t)(target >> 8)};
    uint8_t rsp[258];
    if (exchange(fd, set, sizeof set, rsp) || rsp[0] != 0x40 || rsp[1] != 2 ||
        rsp[2] != 2 || rsp[3] || rsp[4]) return -1;
    return !get_duration(fd, exchange, &current) && current == target ? 1 : -1;
}
#endif
