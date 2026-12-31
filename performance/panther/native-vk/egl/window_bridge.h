#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <stdatomic.h>
#include <native_window/external_window.h>
#include <native_buffer/native_buffer.h>

// Little-endian DRM fourcc describes the actual OHOS byte order.
typedef struct { int ohos, hardware; uint32_t drm; } PantherLayout;
static inline PantherLayout windowLayout(int fmt) {
    switch (fmt) {
    case NATIVEBUFFER_PIXEL_FMT_RGBA_8888: return (PantherLayout){fmt,1,0x34324241};
    case NATIVEBUFFER_PIXEL_FMT_RGBX_8888: return (PantherLayout){fmt,2,0x34324258};
    case NATIVEBUFFER_PIXEL_FMT_BGRA_8888: return (PantherLayout){fmt,5,0x34325241};
    // BGRX uses the BGRA storage class. Its XRGB fourcc and three
    // plane components describe the ignored high byte to the driver.
    case NATIVEBUFFER_PIXEL_FMT_BGRX_8888: return (PantherLayout){fmt,5,0x34325258};
    default: return (PantherLayout){0};
    }
}
// Keep a per-surface logical extent until presentation. The producer can
// change the requested geometry while a frame is already being drawn.
typedef struct {
    OHNativeWindow *window;
    PantherLayout layout;
    atomic_uint refs;
    _Atomic uint64_t extent;
    atomic_bool replacing;
} PantherWindow;
static inline uint64_t windowExtent(int width, int height) {
    return ((uint64_t)(uint32_t)width << 32) | (uint32_t)height;
}
static inline void dropWindow(PantherWindow *w) {
    if (w && atomic_fetch_sub(&w->refs, 1) == 1) {
        OH_NativeWindow_NativeObjectUnreference(w->window);
        free(w);
    }
}

#include <hilog/log.h>
#define PANEL_ERROR(step,w,h,rc) OH_LOG_Print(LOG_APP,LOG_ERROR,0x1200,"PantherWindow",step " %{public}dx%{public}d rc=%{public}d",(int)(w),(int)(h),(int)(rc))
