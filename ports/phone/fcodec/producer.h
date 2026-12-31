#pragma once
#include "render_activity.h"
#include "queue_retry.h"
#include "video_wire.h"
#include "au_ring.h"
#ifdef SA30_REPLAY
#include "replay.h"
#endif
#include "ashmem.h"
#include <sys/mman.h>
#include <unistd.h>
#include "iservice_registry.h"
#include "surface.h"
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <map>
#include <mutex>
#include <thread>

// Included by fcodec.cpp. Only the worker talks to the companion SA.
namespace OHOS::MediaAVCodec::Codec {
class Sa30Producer {
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, LOG_DOMAIN_FRAMEWORK, "SA30B"};
    struct Pending {
        int64_t pts;
        VideoPool::Graphic graphic;
    };
    struct Lease {
        VideoPool::Key key;
        uint64_t id;
        uint64_t inode;
        sptr<SyncFence> release;
    };

    sptr<Surface> surface_;
    VideoPool::Key key_;
    sptr<IRemoteObject> remote_;
    std::atomic<bool> active_{false};
    std::atomic<bool> quitting_{false};
    std::atomic<bool> retired_{false};
    std::atomic<bool> done_{false};
    std::mutex commit_;
    std::mutex mutex_;
    std::condition_variable wake_;
    std::deque<Pending> pending_;
    std::map<uint32_t, Lease> borrowed_;
    std::deque<Lease> returned_;
#ifdef SA30_REPLAY
    Sa30Replay replay_;
#endif
    uint64_t token_ = 0;
    uint64_t lastSubmit_ = 0;
    std::atomic<bool> draining_{false}, endReady_{false}, endPaused_{false};

    bool checkEnd()
    {
        if (!draining_ || endReady_ || !accept()) return true;
        {
            std::lock_guard<std::mutex> guard(mutex_);
            if (!pending_.empty()) return true;
        }
        MessageParcel data, reply;
        if (!header(data, key_) || !data.WriteUint64(token_) || !data.WriteUint64(lastSubmit_)) return false;
        const int rc = send(VideoPool::DRAIN, data, reply);
        endPaused_ = rc == -EINPROGRESS;
        if (rc == 0) endReady_ = true;
        return !rc || rc == -EAGAIN || rc == -EINPROGRESS;
    }
    VideoPool::AuRing *ring_ = nullptr;
    int32_t selected_ = 'O';
    std::atomic<int32_t> mode_{'O'};
    VideoPool::RenderActivity activity_;
    std::thread worker_;

    static bool header(MessageParcel &p, VideoPool::Key k)
    {
        return p.WriteInterfaceToken(u"ohos.sa30") && p.WriteInt32(k.pid) && p.WriteInt32(k.codecId) &&
            p.WriteUint64(k.sid) && p.WriteUint64(k.session) && p.WriteUint64(k.epoch);
    }

    int send(uint32_t code, MessageParcel &data, MessageParcel &reply)
    {
        MessageOption opt;
        int32_t rc;
        if (!remote_ || remote_->SendRequest(code, data, reply, opt) != 0 || !reply.ReadInt32(rc)) {
            remote_ = nullptr;
            return -EIO;
        }
        return rc;
    }

    bool query()
    {
        if (!remote_) {
            auto mgr = SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
            if (!mgr) return false;
            remote_ = mgr->CheckSystemAbility(65941);
            if (!remote_) return false;
        }
        MessageParcel data, reply;
        uint64_t session, epoch;
        if (!header(data, key_) || send(VideoPool::QUERY, data, reply) != 0 ||
            !reply.ReadUint64(session) || !reply.ReadUint64(epoch) || !session || !epoch) {
            return false;
        }
        key_.session = session;
        key_.epoch = epoch;
        int32_t selected = 'B';
        if (reply.GetReadableBytes() && !reply.ReadInt32(selected)) return false;
        if (selected == 'A' || selected == 'C') {
            MessageParcel req, resp;
            if (!header(req, key_) || send(VideoPool::VID_AU, req, resp)) return false;
            int fd = resp.ReadFileDescriptor();
            if (fd < 0) return false;
            void *mem = MAP_FAILED;
            if (AshmemGetSize(fd) == static_cast<int>(sizeof(VideoPool::AuRing))) {
                mem = mmap(nullptr, sizeof(VideoPool::AuRing), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
            }
            close(fd);
            if (mem == MAP_FAILED) return false;
            ring_ = static_cast<VideoPool::AuRing *>(mem);
            if (ring_->epoch != epoch || ring_->cancelled) return false;
        }
        selected_ = selected;
        return selected == 'A' || selected == 'B' || selected == 'C';
    }

    bool offer(const Pending &p)
    {
        MessageParcel data, reply;
        if (!header(data, key_) || !data.WriteUint64(++token_) || !data.WriteInt64(p.pts) ||
            !VideoPool::WriteGraphic(data, p.graphic)) {
            AVCODEC_LOGE("SA30B parcel rejected");
            return false;
        }
        int rc = send(VideoPool::OFFER, data, reply);
        AVCODEC_LOGI("SA30B offer token=%{public}llu seq=%{public}u ino=%{public}llu rc=%{public}d",
            static_cast<unsigned long long>(token_), p.graphic.buffer->GetSeqNum(),
            static_cast<unsigned long long>(VideoPool::Inode(p.graphic.buffer)), rc);
        return rc == 0;
    }

    bool pollDue()
    {
        {
            std::lock_guard<std::mutex> guard(mutex_);
            if (borrowed_.size() >= 3) return true;
        }
        MessageParcel data, reply;
        if (!header(data, key_)) return false;
        int rc = send(VideoPool::POLL, data, reply);
        if (rc == -EAGAIN) return true;
        uint64_t lease, token;
        int64_t pts;
        VideoPool::Graphic g;
        if (rc || !reply.ReadUint64(lease) || !reply.ReadUint64(token) || !reply.ReadInt64(pts) ||
            !VideoPool::ReadGraphic(reply, g)) return false;
        auto b = g.buffer;
        uint32_t seq = b->GetSeqNum();
        Lease item{key_, lease, VideoPool::Inode(b), nullptr};
        std::unique_lock<std::mutex> submit(commit_);
        {
            std::lock_guard<std::mutex> guard(mutex_);
            if (!active_) {
                item.release = g.fence;
                returned_.push_back(item);
                return false;
            }
            if (!borrowed_.emplace(seq, item).second) return false;
        }
        // Gate already determined media time. Do not reuse the now-stale original absolute deadline.
        BufferFlushConfig config{{0, 0, b->GetWidth(), b->GetHeight()}, pts, -1};
        auto err = VideoPool::RetryFull(GSERROR_BUFFER_QUEUE_FULL, mode_ == 'C', [&] {
            return surface_->AttachAndFlushBuffer(b, g.fence, config, false);
        }, [&] {
            AVCODEC_LOGW("SA30C queue full lease=%{public}llu", static_cast<unsigned long long>(lease));
            submit.unlock();
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            submit.lock();
            return active_ && !quitting_ && !retired_ && ring_ && !ring_->cancelled &&
                ring_->epoch == key_.epoch && ring_->due.load() >= pts;
        });
        if (err == GSERROR_BUFFER_QUEUE_FULL) {
            std::lock_guard<std::mutex> guard(mutex_);
            auto it = borrowed_.find(seq);
            if (it != borrowed_.end() && it->second.id == lease && it->second.inode == item.inode) {
                borrowed_.erase(it);
                item.release = g.fence;
                returned_.push_front(item);
                AVCODEC_LOGW("SA30B unsubmitted lease=%{public}llu", static_cast<unsigned long long>(lease));
            }
        }
        AVCODEC_LOGI("SA30B submit token=%{public}llu lease=%{public}llu seq=%{public}u ino=%{public}llu "
            "pts=%{public}lld rc=%{public}d", static_cast<unsigned long long>(token),
            static_cast<unsigned long long>(lease), seq, static_cast<unsigned long long>(item.inode),
            static_cast<long long>(pts), static_cast<int>(err));
        if (err == GSERROR_OK) lastSubmit_ = token;
        return err == GSERROR_OK;
    }

    void returnOne()
    {
        Lease item;
        {
            std::lock_guard<std::mutex> guard(mutex_);
            if (returned_.empty()) return;
            item = returned_.front();
            returned_.pop_front();
        }
        if (item.release->IsValid() && item.release->Wait(0) != 0) {
            std::lock_guard<std::mutex> guard(mutex_);
            returned_.push_back(item);
            return;
        }
        MessageParcel data, reply;
        if (!header(data, item.key) || !data.WriteUint64(item.id) ||
            !VideoPool::WriteFence(data, item.release)) return;
        int rc = send(VideoPool::RETURN, data, reply);
        AVCODEC_LOGI("SA30B return lease=%{public}llu rc=%{public}d",
            static_cast<unsigned long long>(item.id), rc);
    }

    void run()
    {
        struct Done {
            std::atomic<bool> &done;
            ~Done() { done = true; }
        } done{done_};
        while (!quitting_ && !retired_ && !(activity_.take(VideoPool::MonoUs()) && query())) {
            returnOne();
            std::unique_lock<std::mutex> guard(mutex_);
            wake_.wait_for(guard, std::chrono::milliseconds(100));
        }
        if (quitting_) return;
        {
            std::lock_guard<std::mutex> submit(commit_);
            if (quitting_ || retired_) return;
            active_ = true;
            mode_ = selected_;
        }
        AVCODEC_LOGI("SA30B active codec=%{public}d mode=%{public}c", key_.codecId, selected_);
        while (!quitting_) {
            std::deque<Pending> incoming;
            {
                std::unique_lock<std::mutex> guard(mutex_);
                wake_.wait_for(guard, std::chrono::milliseconds(5), [this] {
                    return !pending_.empty() || quitting_;
                });
                incoming.swap(pending_);
            }
            returnOne();
            if (retired_ && !key_.session) {
                std::lock_guard<std::mutex> guard(mutex_);
                if (borrowed_.empty() && returned_.empty()) return;
            }
            // Re-enter after another player released the ticket. Old leases
            // retain their own keys. Never replay pending frames on a new key.
            if (!active_ && !retired_ && !key_.session && mode_ == 'B' &&
                activity_.take(VideoPool::MonoUs()) && query()) {
                std::lock_guard<std::mutex> submit(commit_);
                if (!retired_ && !quitting_ && selected_ == 'B') {
                    active_ = true;
                    AVCODEC_LOGI("SA30B resumed codec=%{public}d", key_.codecId);
                }
                continue;
            }
            for (const auto &p : incoming) {
                if (active_ && !offer(p)) active_ = false;
            }
#ifdef SA30_REPLAY
            if (active_ && mode_ == 'C' && !replay_.step(*ring_, key_.epoch,
                [this](int64_t pts, int64_t desired, const sptr<SurfaceBuffer> &b) {
                    return offer({pts, {b, SyncFence::INVALID_FENCE, desired}});
                })) {
                AVCODEC_LOGE("SA30C secondary output rejected");
                active_ = false;
            }
#endif
            if (active_ && (!pollDue() || !checkEnd())) active_ = false;
            if (!active_ && key_.session) {
                MessageParcel data, reply;
                if (header(data, key_)) (void)send(VideoPool::CANCEL, data, reply);
                key_.session = 0;
                key_.epoch = 0;
            }
        }
        if (key_.session) {
            MessageParcel data, reply;
            if (header(data, key_)) (void)send(VideoPool::CANCEL, data, reply);
        }
    }

public:
    void requestEnd() { draining_ = true; }
    bool endReady() const { return endReady_; }
    bool endPaused() const { return endPaused_; }
    bool retired() const { return retired_; }
    void submitted() { activity_.submitted(VideoPool::MonoUs()); }
    Sa30Producer(sptr<Surface> s, int32_t pid, int32_t id)
        : surface_(s), key_{pid, id, s->GetUniqueId(), 0, 0}, worker_([this] { run(); }) {}

    void cancel()
    {
        std::lock_guard<std::mutex> submit(commit_);
        active_ = false;
        retired_ = true;
        wake_.notify_all();
    }

    bool drained() const { return done_; }

    ~Sa30Producer()
    {
        cancel();
        quitting_ = true;
        wake_.notify_all();
        if (worker_.joinable()) worker_.join();
        if (ring_) munmap(ring_, sizeof(VideoPool::AuRing));
    }

#ifdef SA30_REPLAY
    void configure(const uint8_t *p, size_t size) { replay_.configure(p, size); }

    void record(int64_t tag, const uint8_t *p, uint32_t size, int64_t pts, uint32_t flags,
                bool eos, uint32_t w, uint32_t h)
    {
        if (active_ && mode_ == 'C') {
            if (!replay_.record(ring_, key_.epoch, tag, p, size, pts, flags, eos, w, h)) {
                AVCODEC_LOGE("SA30C ambiguous or full input");
                active_ = false;
            }
        } else if (mode_ == 'O') {
            replay_.configure(p, size);
        }
    }

    bool captures(int64_t tag) const { return active_ && mode_ == 'C' && replay_.captures(tag); }
    void decision(int64_t tag, uint64_t digest, int64_t pts, bool show, int64_t desired, const sptr<SurfaceBuffer> &b)
    {
        if (!ring_ || !replay_.decision(*ring_, key_.epoch, tag, digest, pts, show, desired, b)) {
            AVCODEC_LOGE("SA30C ambiguous primary output");
            active_ = false;
        }
    }
#endif

    bool accept() const { return active_ && !quitting_ && mode_ == 'B'; }
    bool delayed() const { return mode_ == 'A' && !quitting_; }

    template<class Pump>
    int pump(Pump submit)
    {
        if (!active_ || !ring_ || ring_->cancelled) return -ECANCELED;
        int64_t due = ring_->due.load();
        if (due == INT64_MIN) return 0;
        VideoPool::Au a {};
        int64_t limit = due <= INT64_MAX - 50000 ? due + 50000 : due;
        if (!ring_->peek(key_.epoch, limit, a)) return 0;
        int rc = submit(a.eos ? nullptr : ring_->bytes + a.offset, a.size, a.pts);
        if (rc == -EAGAIN) return 0;
        if (rc || !ring_->pop(key_.epoch, a)) return -EIO;
        AVCODEC_LOGI("SA30A send seq=%{public}llu pts=%{public}lld dwell_us=%{public}lld eos=%{public}d",
            static_cast<unsigned long long>(a.seq), static_cast<long long>(a.pts),
            static_cast<long long>(VideoPool::MonoUs() - a.capturedUs), a.eos);
        return 1;
    }

    bool store(const uint8_t *bytes, uint32_t count, int64_t pts, uint32_t flags, bool eos)
    {
        return active_ && ring_ && ring_->push(key_.epoch, bytes, count, pts, flags, eos);
    }

    bool enqueue(int64_t pts, int64_t desired, const sptr<SurfaceBuffer> &b)
    {
        std::lock_guard<std::mutex> guard(mutex_);
        if (!accept() || pending_.size() >= 4) return false;
        // C89 writes the display allocation synchronously in FillFrameBuffer before the callback.
        pending_.push_back({pts, {b, SyncFence::INVALID_FENCE, desired}});
        wake_.notify_one();
        return true;
    }

    bool released(const sptr<SurfaceBuffer> &buf, const sptr<SyncFence> &fence)
    {
        if (!buf) return false;
        std::unique_lock<std::mutex> guard(mutex_);
        auto it = borrowed_.find(buf->GetSeqNum());
        if (it == borrowed_.end()) return false;
        if (VideoPool::Inode(buf) != it->second.inode || !fence) return true;
        Lease item = it->second;
        guard.unlock();
        if (surface_->DetachBufferFromQueue(buf) != GSERROR_OK) {
            AVCODEC_LOGE("SA30B quarantine seq=%{public}u", buf->GetSeqNum());
            return true;
        }
        guard.lock();
        borrowed_.erase(buf->GetSeqNum());
        item.release = fence;
        returned_.push_back(item);
        wake_.notify_one();
        return true;
    }
};
}
