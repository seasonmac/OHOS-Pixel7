#pragma once
#include "codec_factory.h"
#include "codeclist_core.h"

static std::shared_ptr<CodecBase> selectDecoder(const char *path, bool avc, bool baseline)
{
    // Confirm which DSO the unmodified FCodecLoader will see by soname.
    void *loaded = dlopen("libfcodec.z.so", RTLD_NOW);
    if (!loaded) { puts(dlerror()); _exit(1); }
    Dl_info info{};
    CHECK(dladdr(dlsym(loaded, "GetFCodecCapabilityList"), &info));
    CHECK(info.dli_fname && std::string(info.dli_fname) == path);
    const std::string mime = avc ? "video/avc" : "video/hevc";
    const std::string expected = avc ? "OMX.Exynos.AVC.Decoder" : "OMX.Exynos.HEVC.Decoder";
    Format query;
    CHECK(query.PutStringValue("codec_mime", mime));
    CHECK(query.PutIntValue("width", 1920));
    CHECK(query.PutIntValue("height", 1080));
    CHECK(query.PutDoubleValue("frame_rate", 30.0));
    CHECK(query.PutIntValue("codec_vendor_flag", 1));
    CodecListCore core;
    auto &factory = CodecFactory::Instance();
    auto names = factory.GetCodecNameArrayByMime(AVCODEC_TYPE_VIDEO_DECODER, mime);
    auto found = core.FindDecoder(query);
    CapabilityData cap;
    auto rc = core.GetCapability(cap, mime, false, AVCodecCategory::AVCODEC_HARDWARE);
    printf("selection mime=%s names=%zu first=%s found=%s hardware=%s rc=%d\n", mime.c_str(),
        names.size(), names.empty() ? "-" : names.front().c_str(), found.c_str(), cap.codecName.c_str(), rc);
    if (baseline && !avc) {
        CHECK(names.empty() && found.empty() && rc != 0);
        return {};
    }
    CHECK(!names.empty() && names.front() == expected && found == expected && !rc && cap.codecName == expected);
    CHECK(core.FindCodecType(expected) == CodecType::AVCODEC_VIDEO_CODEC);
    if (!avc) {
        CHECK(cap.frameRate.maxVal == 30 && cap.width.maxVal == 1920 && cap.height.maxVal == 1080);
        CHECK(query.PutDoubleValue("frame_rate", 60.0));
        double rate = 0;
        CHECK(query.GetDoubleValue("frame_rate", rate) && rate == 60.0);
        CHECK(core.FindDecoder(query).empty());
        CHECK(query.PutDoubleValue("frame_rate", 30.0));
        CHECK(query.PutIntValue("width", 3840));
        CHECK(core.FindDecoder(query).empty());
    }
    auto decoder = factory.CreateCodecByName(names.front());
    CHECK(decoder);
    if (!baseline) puts("capability");
    return decoder;
}
