#pragma once
#include <algorithm>
#include <cstdint>
#include <deque>
#include <optional>
#include <tuple>
#include <utility>

namespace VideoPool {
struct Key {
    int32_t pid;
    int32_t codecId;
    uint64_t sid;
    uint64_t session;
    uint64_t epoch;

    bool operator==(const Key &k) const
    {
        return std::tie(pid, codecId, sid, session, epoch) ==
               std::tie(k.pid, k.codecId, k.sid, k.session, k.epoch);
    }
};

// All operations are serialized by the service. Closed generations may only return leases.
template<class T>
class Ledger {
public:
    struct Item {
        Key key;
        uint64_t token;
        int64_t pts;
        uint64_t inode;
        uint32_t seq;
        size_t bytes;
        T payload;
        uint64_t lease = 0;
        int64_t schedule = INT64_MIN;
    };

    void reset(uint64_t session, uint64_t epoch)
    {
        session_ = session;
        epoch_ = epoch;
        lastToken_ = 0;
        lastPts_ = INT64_MIN;
        for (const auto &item : waiting_) {
            bytes_ -= item.bytes;
        }
        waiting_.clear();
        if (!session && !epoch) {
            // Session terminated. Release our references only, never recycle these
            // allocations. Binder/Surface keep their own handles until presentation.
            for (const auto &item : inFlight_) {
                bytes_ -= item.bytes;
                receipts_.emplace_back(item.key, item.lease);
                if (receipts_.size() > 128) receipts_.pop_front();
            }
            inFlight_.clear();
        }
    }

    bool offer(Key k, uint64_t token, int64_t pts, uint64_t ino, uint32_t seq, size_t bytes, T payload,
               int64_t schedule = INT64_MIN)
    {
        if (session_ != k.session || epoch_ != k.epoch || token <= lastToken_ || pts <= lastPts_ ||
            !bytes || bytes > MAX_BYTES || !ino) {
            return false;
        }
        const auto clash = [ino, seq](const Item &x) { return x.inode == ino || x.seq == seq; };
        if (std::any_of(waiting_.begin(), waiting_.end(), clash) ||
            std::any_of(inFlight_.begin(), inFlight_.end(), clash)) {
            return false;
        }
        // Never reclaim a borrowed buffer. A slow Surface can temporarily hold
        // all three output slots while the app continues to render at 30 fps.
        while(waiting_.size()+inFlight_.size()>=110 || bytes>MAX_BYTES-bytes_) {
            if(schedule<3000000 || waiting_.empty() || !(waiting_.front().key==k) ||
               waiting_.front().schedule>schedule-3000000) return false;
            bytes_-=waiting_.front().bytes;
            waiting_.pop_front();
        }
        waiting_.push_back({k, token, pts, ino, seq, bytes, std::move(payload), 0,
                            schedule == INT64_MIN ? pts : schedule});
        bytes_ += bytes;
        lastToken_ = token;
        lastPts_ = pts;
        return true;
    }

    std::optional<Item> poll(Key k, int64_t dueUs, bool paused)
    {
        if (paused || inFlight_.size() >= 8 || waiting_.empty() || waiting_.front().schedule > dueUs ||
            !(waiting_.front().key == k) || nextLease_ == UINT64_MAX) {
            return {};
        }
        inFlight_.push_back(std::move(waiting_.front()));
        waiting_.pop_front();
        inFlight_.back().lease = ++nextLease_;
        return inFlight_.back();
    }

    bool finish(Key k, uint64_t lease)
    {
        auto it = std::find_if(inFlight_.begin(), inFlight_.end(), [&](const Item &x) {
            return x.lease == lease && x.key == k;
        });
        if (it == inFlight_.end()) {
            return std::find(receipts_.begin(), receipts_.end(), std::make_pair(k, lease)) != receipts_.end();
        }
        bytes_ -= it->bytes;
        receipts_.emplace_back(k, lease);
        if (receipts_.size() > 128) {
            receipts_.pop_front();
        }
        inFlight_.erase(it);
        return true;
    }

private:
    static constexpr size_t MAX_BYTES = 384U * 1024U * 1024U;
    std::deque<Item> waiting_;
    std::deque<Item> inFlight_;
    std::deque<std::pair<Key, uint64_t>> receipts_;
    size_t bytes_ = 0;
    uint64_t session_ = 0;
    uint64_t epoch_ = 0;
    uint64_t nextLease_ = 0;
    uint64_t lastToken_ = 0;
    int64_t lastPts_ = INT64_MIN;
};
}
