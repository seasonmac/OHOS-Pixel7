#pragma once
#include <multimedia/player_framework/native_avdemuxer.h>
#include <multimedia/player_framework/native_avsource.h>
#include <multimedia/player_framework/native_avbuffer.h>
#include <multimedia/player_framework/native_avformat.h>
#include <multimedia/player_framework/native_avcodec_base.h>

// Single video track, closed GOP test clip.
class Mp4Input {
    std::unique_ptr<FILE, decltype(&fclose)> file{nullptr, fclose};
    std::unique_ptr<OH_AVSource, decltype(&OH_AVSource_Destroy)> source{nullptr, OH_AVSource_Destroy};
    std::unique_ptr<OH_AVDemuxer, decltype(&OH_AVDemuxer_Destroy)> demux{nullptr, OH_AVDemuxer_Destroy};
    std::unique_ptr<OH_AVBuffer, decltype(&OH_AVBuffer_Destroy)> buffer{nullptr, OH_AVBuffer_Destroy};
    bool first = true;
public:
    bool avc;
    explicit Mp4Input(bool h264) : avc(h264) {}
    bool open() {
        file.reset(fopen("input.mp4", "rb"));
        if (!file || fseek(file.get(), 0, SEEK_END)) return false;
        source.reset(OH_AVSource_CreateWithFD(fileno(file.get()), 0, ftell(file.get())));
        if (!source) return false;
        demux.reset(OH_AVDemuxer_CreateWithSource(source.get()));
        buffer.reset(OH_AVBuffer_Create(4 * 1024 * 1024));
        return demux && buffer && !OH_AVDemuxer_SelectTrackByID(demux.get(), 0);
    }
    bool configure(PantherMfc &mfc, unsigned start) {
        first = true;
        if (start && OH_AVDemuxer_SeekToTime(demux.get(), 12000, SEEK_MODE_PREVIOUS_SYNC)) return false;
        std::unique_ptr<OH_AVFormat, decltype(&OH_AVFormat_Destroy)> fmt{
            OH_AVSource_GetTrackFormat(source.get(), 0), OH_AVFormat_Destroy};
        const char *mime = nullptr;
        if (!fmt || !OH_AVFormat_GetStringValue(fmt.get(), OH_MD_KEY_CODEC_MIME, &mime) ||
            !mime || strcmp(mime, avc ? "video/avc" : "video/hevc")) return false;
        uint8_t *p = nullptr;
        size_t size = 0;
        if (!OH_AVFormat_GetBuffer(fmt.get(), OH_MD_KEY_CODEC_CONFIG, &p, &size)) {
            printf("native start=%u config=absent\n", start);
            return true;
        }
        if (!p || size < 4 || size > 4194304) return false;
        printf("native start=%u config=%zu prefix=%02x%02x%02x%02x\n", start, size, p[0],p[1],p[2],p[3]);
        return !mfc.send(p, size, 0);
    }
    bool read(std::vector<uint8_t> &data, unsigned &n, int64_t &pts) {
        OH_AVCodecBufferAttr attr{};
        int rc = OH_AVDemuxer_ReadSampleBuffer(demux.get(), 0, buffer.get());
        if (rc || OH_AVBuffer_GetBufferAttr(buffer.get(), &attr)) {
            printf("native read error=%d\n", rc);
            return false;
        }
        if (attr.flags & AVCODEC_BUFFER_FLAGS_EOS) {
            n = 0;
            puts("native eos");
            return true;
        }
        auto base = OH_AVBuffer_GetAddr(buffer.get());
        if (!base || attr.offset < 0 || attr.size < 4 || attr.size > OH_AVBuffer_GetCapacity(buffer.get()) - attr.offset ||
            static_cast<size_t>(attr.size) > data.size()) return false;
        n = attr.size;
        pts = attr.pts;
        auto p = base + attr.offset;
        if (first) {
            printf("native sample=%u pts=%" PRId64 " flags=%u prefix=%02x%02x%02x%02x\n",
                   n, pts, attr.flags, p[0],p[1],p[2],p[3]);
            first = false;
        }
        memcpy(data.data(), p, n);
        return true;
    }
};
