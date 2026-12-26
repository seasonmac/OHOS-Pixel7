#pragma once
#include <stdint.h>
#include <stddef.h>

// Single private inherited SOCK_SEQPACKET, never a filesystem socket.
// Packets contain only the fields consumed by the HDI adapter.
enum { WORKER_FD = 3, READY = 1, STATUS, STOP, STOPPED, ERROR_REPORT, FIX, SATELLITES, LIMIT_REACHED };
typedef struct { uint32_t kind, value; } Header;
typedef struct {
    Header h;
    double latitude, longitude;
    int64_t timeMs;
    float accuracy;
    uint32_t reserved;
} Fix;
typedef struct {
    int16_t id;
    uint8_t constellation, flags;
    float cn0, elevation, azimuth, carrier;
} Sv;
typedef struct { Header h; Sv list[64]; } Satellites;
typedef union { Header h; Fix fix; Satellites sats; } Packet;
