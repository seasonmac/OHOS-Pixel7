#pragma once
#include <atomic>
#include <string>
namespace OHOS::Rosen {
inline std::atomic_uint pantherPanelPowerOff{0};
struct PantherMetrics {
    std::atomic_uint frames{0}, submitted{0}, fallback{0}, lost{0}, fenced{0}, syncSubmit{0}, presentFailed{0}, yuv{0}, videoImports{0}, videoUploads{0}, textures{0}, bitmap{0}, captures{0}, asyncCaptures{0}, captureFallback{0}, captureFailed{0};
    std::string Dump() const
    {
        return "Panther RSUniRender screen (Skia Ganesh/Vulkan) frames=" + std::to_string(frames.load()) +
            " submitted=" + std::to_string(submitted.load()) + " fallback=" + std::to_string(fallback.load()) +
            " lost=" + std::to_string(lost.load()) + " yuvTextures=" + std::to_string(yuv.load()) +
            " videoImports=" + std::to_string(videoImports.load()) + " videoUploads=" + std::to_string(videoUploads.load()) +
            " dmaTextures=" + std::to_string(textures.load()) + " bitmapUploads=" + std::to_string(bitmap.load()) +
            " asyncCaptures=" + std::to_string(asyncCaptures.load()) + " gpuCaptures=" + std::to_string(captures.load()) + " captureFallback=" +
            std::to_string(captureFallback.load()) + " fenced=" + std::to_string(fenced.load()) +
            " syncSubmit=" + std::to_string(syncSubmit.load()) + " presentFailed=" +
            std::to_string(presentFailed.load()) + " captureFailed=" + std::to_string(captureFailed.load()) + "\nGLES diagnostic context\n";
    }
};
extern PantherMetrics pantherMetrics;
}
