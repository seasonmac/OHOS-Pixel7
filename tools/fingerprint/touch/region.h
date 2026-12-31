// Offline integration only. No event handling or enable operation.
#ifndef PANTHER_FTH_REGION_H
#define PANTHER_FTH_REGION_H
#include <stdint.h>

struct FthRegionV7 {
    uint32_t version;
    uint8_t enabled;
    uint8_t reserved[3];
    int32_t left, top, right, bottom;
    uint32_t tail[2];
};

enum FthResult {
    FTH_WRITES_ACCEPTED = 0, // No configuration readback exists.
    FTH_INVALID_BASELINE = 1,
    FTH_INVALID_DEVICE = 2,
    FTH_QUERY_FAILED = 4,
    FTH_STAGE_FAILED = 8,
    FTH_RESTORE_FAILED = 16,
    FTH_CLOSE_FAILED = 32
};

struct FthRegionV7 PantherInactiveRegion(void);

// Consumes the sole descriptor, including on failure. Only a lifecycle owner
// with the exact prior disabled packet and uninterrupted ownership may call.
// NULL means unknown, so no write is permitted. Returns FthResult flags.
int PantherCheckInactiveRegion(int ownedFd, const struct FthRegionV7 *previous);
#endif
