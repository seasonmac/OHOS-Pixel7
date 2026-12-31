#pragma once
#include "replay_match.h"
#include "fcodec_utils.h"
#include <mutex>

// No Surface connection in this decoder. Only approved primary decisions can reach the SA.
namespace OHOS::MediaAVCodec::Codec {
class Sa30Replay {
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, LOG_DOMAIN_FRAMEWORK, "SA30C"};
    struct Metadata {
        BufferRequestConfig cfg;
        int64_t desired;
        std::vector<uint8_t> crop;
        std::vector<uint8_t> color;
    };
    std::mutex mutex_;
    VideoPool::AnnexHeaders config_;
    VideoPool::Matcher match_;
    std::map<int64_t, Metadata> metadata_;
    std::atomic<int64_t> firstTag_{0};
    std::unique_ptr<PantherMfc> secondary_;
    std::vector<uint8_t> startSps_, startPps_;
    uint32_t width_ = 0, height_ = 0;
    bool eof_ = false;
    bool metadataLogged_ = false;

    static sptr<SurfaceBuffer> render(const Metadata &m, unsigned w, unsigned h, const uint8_t *y, unsigned ys,
        const uint8_t *uv, unsigned uvs)
    {
        if (m.cfg.width != static_cast<int32_t>(w) || m.cfg.height != static_cast<int32_t>(h) ||
            m.cfg.format != GRAPHIC_PIXEL_FMT_YCBCR_420_SP || (m.cfg.usage & BUFFER_USAGE_PROTECTED) ||
            !y || !uv || ys < w || uvs < w || (w | h) & 1U) {
            AVCODEC_LOGE("SA30C layout cfg=%{public}dx%{public}d fmt=%{public}d frame=%{public}ux%{public}u",
                m.cfg.width, m.cfg.height, m.cfg.format, w, h);
            return nullptr;
        }
        auto b = SurfaceBuffer::Create();
        auto cfg = m.cfg;
        if (!b) {
            AVCODEC_LOGE("SA30C create failed");
            return nullptr;
        }
        auto allocRc = b->Alloc(cfg);
        if (allocRc != GSERROR_OK) {
            AVCODEC_LOGE("SA30C alloc failed rc=%{public}d usage=%{public}llu align=%{public}d",
                static_cast<int>(allocRc), static_cast<unsigned long long>(cfg.usage), cfg.strideAlignment);
            return nullptr;
        }
        int32_t stride = b->GetStride();
        if (stride < static_cast<int32_t>(w) || (stride & 1) || stride > 16384 || h > 4096) {
            AVCODEC_LOGE("SA30C stride rejected stride=%{public}d width=%{public}u", stride, w);
            return nullptr;
        }
        if ((!m.crop.empty() && b->SetMetadata(ATTRKEY_CROP_REGION, m.crop) != GSERROR_OK) ||
            (!m.color.empty() && b->SetMetadata(ATTRKEY_COLORSPACE_INFO, m.color) != GSERROR_OK)) {
            AVCODEC_LOGE("SA30C metadata write failed");
            return nullptr;
        }
        auto av = AVBuffer::CreateAVBuffer(b);
        if (!av || !av->memory_) {
            AVCODEC_LOGE("SA30C AVBuffer create failed");
            return nullptr;
        }
        // WriteSurfaceData appends at GetSize(). FCodec::FillFrameBuffer resets the
        // logical size even for freshly wrapped full-size SurfaceBuffer allocations.
        int32_t expected = stride * static_cast<int32_t>(h + h / 2);
        auto mem = av->memory_;
        int32_t capacity = mem->GetCapacity();
        int32_t initial = mem->GetSize();
        if (capacity < expected || mem->GetOffset() != 0 || b->GetSize() < static_cast<uint32_t>(expected)) {
            AVCODEC_LOGE("SA30C capacity rejected cap=%{public}d expected=%{public}d offset=%{public}d",
                capacity, expected, mem->GetOffset());
            return nullptr;
        }
        auto sizeRc = mem->SetSize(0);
        if (mem->GetSize() != 0 || sizeRc != OHOS::Media::Status::OK) {
            AVCODEC_LOGE("SA30C reset failed rc=%{public}d initial=%{public}d",
                static_cast<int>(sizeRc), initial);
            return nullptr;
        }
        Format fmt;
        fmt.PutIntValue(MediaDescriptionKey::MD_KEY_WIDTH, static_cast<int32_t>(w));
        fmt.PutIntValue(MediaDescriptionKey::MD_KEY_HEIGHT, static_cast<int32_t>(h));
        fmt.PutIntValue(MediaDescriptionKey::MD_KEY_PIXEL_FORMAT, static_cast<int32_t>(VideoPixelFormat::NV12));
        uint8_t *planes[4]{const_cast<uint8_t *>(y), const_cast<uint8_t *>(uv)};
        int32_t strides[4]{static_cast<int32_t>(ys), static_cast<int32_t>(uvs)};
        SurfaceInfo info{static_cast<uint32_t>(b->GetStride()), nullptr, planes, strides};
        int32_t writeRc = WriteSurfaceData(mem, info, fmt);
        if (writeRc != AVCS_ERR_OK || mem->GetSize() != expected) {
            AVCODEC_LOGE("SA30C write failed rc=%{public}d initial=%{public}d got=%{public}d "
                "expected=%{public}d stride=%{public}d y=%{public}u uv=%{public}u",
                writeRc, initial, mem->GetSize(), expected, stride, ys, uvs);
            return nullptr;
        }
        static std::atomic<bool> logged{false};
        if (!logged.exchange(true)) {
            AVCODEC_LOGI("SA30C write success initial=%{public}d bytes=%{public}d stride=%{public}d",
                initial, expected, stride);
        }
        return b;
    }

public:
    void configure(const uint8_t *p, size_t size)
    {
        if (p && size) config_.scan(p, size);
    }

    bool record(VideoPool::AuRing *ring, uint64_t epoch, int64_t tag, const uint8_t *p, uint32_t size,
                int64_t pts, uint32_t flags, bool eos, uint32_t width, uint32_t height)
    {
        auto n = config_.scan(p, size);
        if (!ring) return true;
        if (eos) return firstTag_ && !size && ring->push(epoch, nullptr, 0, pts, flags, true);
        if (!n.pictures && !firstTag_) return true;
        if (n.pictures != 1 || !tag) return false;
        if (!firstTag_) {
            if (!n.idr || !config_.ready()) return true;
            startSps_ = config_.sps;
            startPps_ = config_.pps;
            width_ = width;
            height_ = height;
            firstTag_ = tag;
            AVCODEC_LOGI("SA30C idr tag=%{public}lld pts=%{public}lld", static_cast<long long>(tag),
                static_cast<long long>(pts));
        }
        if (tag - firstTag_ != static_cast<int64_t>(ring->written.load())) return false;
        std::lock_guard<std::mutex> guard(mutex_);
        if (!match_.input(tag, pts)) return false;
        return ring->push(epoch, p, size, pts, flags, false, false);
    }

    bool captures(int64_t tag) const
    {
        return firstTag_ && (tag <= 0 || tag >= firstTag_);
    }

    bool decision(VideoPool::AuRing &ring, uint64_t epoch, int64_t tag, uint64_t digest, int64_t pts, bool show, int64_t desired, const sptr<SurfaceBuffer> &b)
    {
        Metadata meta {};
        if (show) {
            if (!b) return false;
            auto cropRc = b->GetMetadata(ATTRKEY_CROP_REGION, meta.crop);
            auto colorRc = b->GetMetadata(ATTRKEY_COLORSPACE_INFO, meta.color);
            if (cropRc != GSERROR_OK) meta.crop.clear();
            if (colorRc != GSERROR_OK) meta.color.clear();
            meta.cfg = b->GetBufferRequestConfig();
            meta.desired = desired;
            std::lock_guard<std::mutex> info(mutex_);
            if (!metadataLogged_) {
                metadataLogged_ = true;
                AVCODEC_LOGI("SA30C metadata crop=%{public}d color=%{public}d cfg=%{public}dx%{public}d fmt=%{public}d",
                    static_cast<int>(cropRc), static_cast<int>(colorRc), meta.cfg.width, meta.cfg.height, meta.cfg.format);
            }
        }
        std::lock_guard<std::mutex> guard(mutex_);
        if (!tag) {
            tag = match_.recover(pts, true);
            AVCODEC_LOGI("SA30C primary pending proof tag=%{public}lld", static_cast<long long>(tag));
        }
        if (!match_.primary(tag, pts, show, digest)) {
            AVCODEC_LOGE("SA30C primary mismatch tag=%{public}lld pts=%{public}lld first=%{public}lld",
                static_cast<long long>(tag), static_cast<long long>(pts), static_cast<long long>(firstTag_.load()));
            return false;
        }
        if (show) {
            metadata_.emplace(tag, std::move(meta));
            if (ring.first.load() == INT64_MIN) {
                if (!ring.startReplay(epoch, pts)) return false;
                AVCODEC_LOGI("SA30C anchor tag=%{public}lld pts=%{public}lld",
                    static_cast<long long>(tag), static_cast<long long>(pts));
            }
        }
        AVCODEC_LOGI("SA30C decision tag=%{public}lld pts=%{public}lld show=%{public}d",
            static_cast<long long>(tag), static_cast<long long>(pts), show);
        return true;
    }

    template<class Output>
    bool step(VideoPool::AuRing &ring, uint64_t epoch, Output output)
    {
        if (!firstTag_ || eof_) return true;
        if (!secondary_) {
            secondary_ = std::make_unique<PantherMfc>();
            secondary_->compareFrames = true;
            int rc = secondary_->init(width_, height_);
            AVCODEC_LOGI("SA30C secondary init=%{public}d", rc);
            if (rc || secondary_->send(startSps_.data(), startSps_.size(), 0) ||
                secondary_->send(startPps_.data(), startPps_.size(), 0)) return false;
        }
        int64_t due = ring.due.load();
        if (due == INT64_MIN || due > INT64_MAX - 250000) return true;
        VideoPool::Au au {};
        if (ring.peek(epoch, due + 250000, au)) {
            int rc = secondary_->send(au.eos ? nullptr : ring.bytes + au.offset, au.size, au.pts);
            if (rc && rc != -EAGAIN) {
                AVCODEC_LOGE("SA30C send rc=%{public}d", rc);
                return false;
            }
            if (!rc && !ring.pop(epoch, au)) return false;
        }
        sptr<SurfaceBuffer> rendered;
        int64_t when = 0, desired = -1;
        int rc = secondary_->receive([&](unsigned w, unsigned h, const uint8_t *y, unsigned ys,
            const uint8_t *uv, unsigned uvs, int64_t pts) -> int {
            int64_t cookie = secondary_->verifiedCookie;
            if (cookie < 0 || cookie > INT64_MAX - firstTag_) return -EINVAL;
            int64_t tag = cookie ? firstTag_ + cookie - 1 : 0;
            Metadata meta {};
            {
                std::lock_guard<std::mutex> guard(mutex_);
                if (!cookie) tag = match_.recover(pts, false);
                auto show = match_.consume(tag, pts, secondary_->frameDigest);
                if (show && !cookie) {
                    AVCODEC_LOGI("SA30C recovered by order+pts+NV12 tag=%{public}lld", static_cast<long long>(tag));
                }
                if (!show) {
                    AVCODEC_LOGE("SA30C secondary mismatch cookie=%{public}lld tag=%{public}lld pts=%{public}lld",
                        static_cast<long long>(cookie), static_cast<long long>(tag), static_cast<long long>(pts));
                    return -EINVAL;
                }
                AVCODEC_LOGI("SA30C decoded tag=%{public}lld pts=%{public}lld show=%{public}d",
                    static_cast<long long>(tag), static_cast<long long>(pts), *show);
                if (!*show) return 0;
                auto it = metadata_.find(tag);
                if (it == metadata_.end()) return -EINVAL;
                meta = std::move(it->second);
                metadata_.erase(it);
            }
            when = pts;
            desired = meta.desired;
            rendered = render(meta, w, h, y, ys, uv, uvs);
            return rendered ? 0 : -EINVAL;
        });
        if (rc == -EPIPE) eof_ = true;
        if (rc && rc != -EAGAIN && rc != -EPIPE) {
            AVCODEC_LOGE("SA30C receive rc=%{public}d", rc);
            return false;
        }
        return !rendered || output(when, desired, rendered);
    }
};
}
