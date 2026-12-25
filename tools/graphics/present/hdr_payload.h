#pragma once
#include <native_buffer/native_buffer.h>

// Expected SMPTE 2086 and CTA-861 values for the pattern in present.c.
static const OH_NativeBuffer_StaticMetadata payload = {
    {{.708f,.292f}, {.170f,.797f}, {.131f,.046f}, {.3127f,.329f}, 1000.f,.005f}, {1000.f,400.f}};
static_assert(sizeof(payload) == 48);
