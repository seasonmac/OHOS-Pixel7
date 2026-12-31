// OHOS 7 native_buffer.cpp returns metadata allocated with new uint8_t[].
#include <hilog/log.h>
#include <native_buffer/native_buffer.h>
#include <native_window/external_window.h>
#include <cstring>
#include <unistd.h>
#include "hdr_payload.h"

extern "C" void logLastBuffer(OHNativeWindow *window)
{
    OHNativeWindowBuffer *last = nullptr;
    int fence = -1;
    float matrix[16] = {};
    int rc = OH_NativeWindow_GetLastFlushedBufferV2(window, &last, &fence, matrix);
    if (fence >= 0) close(fence);
    // Only query metadata after queue idle. No pixel mapping or fence wait.
    OH_NativeBuffer *buffer = nullptr;
    if (!rc) rc = OH_NativeBuffer_FromNativeWindowBuffer(last, &buffer);
    if (rc || !buffer) {
        OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevHDR", "last failed rc=%{public}d", rc);
    } else {
        OH_NativeBuffer_Config cfg = {};
        OH_NativeBuffer_GetConfig(buffer, &cfg);
        OH_NativeBuffer_ColorSpace space = OH_COLORSPACE_NONE;
        int colorRc = OH_NativeBuffer_GetColorSpace(buffer, &space);
        int32_t size = 0;
        uint8_t *data = nullptr;
        int type = -1;
        int typeRc = OH_NativeBuffer_GetMetadataValue(buffer, OH_HDR_METADATA_TYPE, &size, &data);
        if (!typeRc && data && size == sizeof(type)) std::memcpy(&type, data, sizeof(type));
        delete[] data;
        data = nullptr;
        size = 0;
        int staticRc = OH_NativeBuffer_GetMetadataValue(buffer, OH_HDR_STATIC_METADATA, &size, &data);
        bool matches = !staticRc && data && size == sizeof(payload) &&
            !std::memcmp(data, &payload, sizeof(payload));
        delete[] data;
        OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevHDR",
            "last fmt=%{public}d space=%{public}d colorRc=%{public}d type=%{public}d typeRc=%{public}d bytes=%{public}d staticRc=%{public}d match=%{public}d",
            cfg.format, space, colorRc, type, typeRc, size, staticRc, matches);
    }
    if (last) OH_NativeWindow_NativeObjectUnreference(last);
}
