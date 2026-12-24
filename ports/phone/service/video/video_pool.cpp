#include "video_wire.h"
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <sys/sysinfo.h>
#include <mutex>
#include <sys/mman.h>
#include <unistd.h>
#include "ashmem.h"
#include "au_ring.h"

namespace VideoPool {
namespace {
Ledger<Graphic> pool;
std::mutex lock;
uint64_t currentSession = 0;
uint64_t currentEpoch = 0;
bool cancelled = false;
int64_t firstPts = INT64_MIN;
AuRing *compressed = nullptr;

// Re-evaluate headroom on the serialized B path, not in the audio callback.
// MemAvailable includes reclaimable cache. A restricted service may only
// have sysinfo; fall back to its conservative estimate of immediately free RAM.
size_t VideoBudget()
{
    using Clock = std::chrono::steady_clock;
    static Clock::time_point next;
    static size_t target = SIZE_MAX;
    const auto now = Clock::now();
    if (now < next) return target;
    next = now + std::chrono::milliseconds(250);
    size_t available = 0;
    bool measured = false;
    if (FILE *file = std::fopen("/proc/meminfo", "r")) {
        char line[128];
        while (std::fgets(line, sizeof(line), file)) {
            if (std::sscanf(line, "MemAvailable: %zu kB", &available) == 1) {
                available *= 1024;
                measured = true;
                break;
            }
        }
        std::fclose(file);
    }
    if (!measured) {
        struct sysinfo info {};
        if (sysinfo(&info) != 0) return target;
        available = (info.freeram + info.bufferram) * info.mem_unit;
    }
    // Include resident frames to avoid counting their allocation twice.
    target = pool.bytesHeld() / 2 + available / 2;
    return target;
}

void CloseCompressed()
{
    if (!compressed) return;
    compressed->cancelled = true;
    munmap(compressed, sizeof(AuRing));
    compressed = nullptr;
}

int Status(OHOS::MessageParcel &reply, int32_t rc)
{
    return reply.WriteInt32(rc) ? 0 : -EIO;
}
}

int64_t FirstPts()
{
    std::lock_guard<std::mutex> guard(lock);
    return compressed ? compressed->first.load() : firstPts;
}

void Reset(uint64_t session, uint64_t epoch)
{
    std::lock_guard<std::mutex> guard(lock);
    CloseCompressed();
    currentSession = session;
    currentEpoch = epoch;
    cancelled = false;
    firstPts = INT64_MIN;
    pool.reset(session, epoch);
}

int Handle(uint32_t code, OHOS::MessageParcel &data, OHOS::MessageParcel &reply, const VideoGate &gate)
{
    Key k {};
    if (!Header(data, k)) {
        return Status(reply, -EINVAL);
    }
    // Caller authentication is performed by the SA before dispatch, including late returns.
    if (code == RETURN) {
        uint64_t lease;
        OHOS::sptr<OHOS::SyncFence> fence;
        if (!data.ReadUint64(lease) || !ReadFence(data, fence) || data.GetReadableBytes()) {
            return Status(reply, -EINVAL);
        }
        if (fence->IsValid() && fence->Wait(0) != 0) {
            return Status(reply, -EAGAIN);
        }
        std::lock_guard<std::mutex> guard(lock);
        return Status(reply, pool.finish(k, lease) ? 0 : -ENOENT);
    }
    if (!gate.enabled || (gate.mode != 'B' && gate.mode != 'A' && gate.mode != 'C') || !gate.session || !gate.epoch || !gate.sid ||
        k.pid <= 0 || k.codecId < 0 || k.pid != gate.pid || k.codecId != gate.codecId || k.sid != gate.sid) {
        return Status(reply, -EACCES);
    }
    Graphic frame;
    uint64_t token = 0;
    int64_t pts = 0;
    if (code == OFFER && gate.mode == 'A') return Status(reply, -EINVAL);
    if (code == OFFER && (!data.ReadUint64(token) || !data.ReadInt64(pts) || !ReadGraphic(data, frame))) {
        return Status(reply, -EINVAL);
    }
    if (data.GetReadableBytes()) {
        return Status(reply, -EINVAL);
    }
    std::unique_lock<std::mutex> guard(lock);
    if (gate.session != currentSession || gate.epoch != currentEpoch || cancelled) {
        return Status(reply, -ESTALE);
    }
    if (code == QUERY && !k.session && !k.epoch) {
        return reply.WriteInt32(0) && reply.WriteUint64(gate.session) &&
            reply.WriteUint64(gate.epoch) && reply.WriteInt32(gate.mode) ? 0 : -EIO;
    }
    if (k.session != gate.session || k.epoch != gate.epoch) {
        return Status(reply, -ESTALE);
    }
    if (code == CANCEL) {
        CloseCompressed();
        cancelled = true;
        firstPts = INT64_MIN;
        pool.reset(0, 0);
        return Status(reply, 0);
    }
    if (code == VID_AU && gate.mode != 'B' && !compressed) {
        int fd = OHOS::AshmemCreate("sa30_au", sizeof(AuRing));
        if (fd < 0) return Status(reply, -ENOMEM);
        void *mem = mmap(nullptr, sizeof(AuRing), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (mem == MAP_FAILED) {
            close(fd);
            return Status(reply, -ENOMEM);
        }
        compressed = new(mem) AuRing;
        compressed->epoch = k.epoch;
        const bool ok = reply.WriteInt32(0) && reply.WriteFileDescriptor(fd);
        close(fd);
        if (!ok) CloseCompressed();
        return ok ? 0 : -EIO;
    }
    if (code == OFFER) {
        const auto &b = frame.buffer;
        const bool raw = gate.mode == 'B';
        const auto schedule = raw && gate.captureUs == INT64_MIN ? pts : gate.captureUs;
        if (!pool.offer(k, token, pts, Inode(b), b->GetSeqNum(), b->GetSize(), frame,
                        schedule, raw ? VideoBudget() : SIZE_MAX,
                        gate.captureUs == INT64_MIN ? INT64_MIN : gate.presentedUs)) {
            return Status(reply, -ENOBUFS);
        }
        if (firstPts == INT64_MIN) {
            firstPts = pts;
        }
        return Status(reply, 0);
    }
    if (code != POLL) {
        return Status(reply, -EINVAL);
    }
    if (compressed) compressed->due = gate.paused ? INT64_MIN : gate.presentedUs;
    auto due = pool.poll(k, gate.presentedUs, gate.paused);
    guard.unlock();
    if (!due) {
        return Status(reply, -EAGAIN);
    }
    // Failed serialization or a lost Binder reply quarantines this lease. Never replay a poll.
    return reply.WriteInt32(0) && reply.WriteUint64(due->lease) && reply.WriteUint64(due->token) &&
        reply.WriteInt64(due->pts) && WriteGraphic(reply, due->payload) ? 0 : -EIO;
}
}
