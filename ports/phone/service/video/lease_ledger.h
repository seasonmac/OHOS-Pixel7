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

    size_t bytesHeld() const { return bytes_; }

    bool offer(Key k, uint64_t token, int64_t pts, uint64_t ino, uint32_t seq, size_t bytes, T payload,
               int64_t schedule = INT64_MIN, size_t targetBytes = SIZE_MAX,
               int64_t dueUs = INT64_MIN)
    {
        if (session_ != k.session || epoch_ != k.epoch || token <= lastToken_ || pts <= lastPts_ ||
            !bytes || bytes >= SIZE_MAX - bytes_ || !ino) {
            return false;
        }
        const auto clash = [ino, seq](const Item &x) { return x.inode == ino || x.seq == seq; };
        if (std::any_of(waiting_.begin(), waiting_.end(), clash) ||
            std::any_of(inFlight_.begin(), inFlight_.end(), clash)) {
            return false;
        }
        if (schedule == INT64_MIN) {
            // The compressed replay path has a separate, unchanged contract.
            if (waiting_.size() + inFlight_.size() >= 110 || bytes_ + bytes > REPLAY_BYTES) return false;
        } else {
            if (!waiting_.empty() && schedule < waiting_.back().schedule) return false;
            // A frozen capture clock must not accumulate frames indefinitely.
            if (waiting_.size() >= 2 && waiting_.back().schedule == schedule) {
                bytes_ -= waiting_.back().bytes;
                waiting_.pop_back();
            }
            // OFFER can precede POLL. Keep the only due frame even under
            // pressure. Borrowed frames and the newest EOS token are protected.
            // Use the same deadline as POLL when audio startup delays release.
            if (dueUs == INT64_MIN && schedule >= DELAY_US) dueUs = schedule - DELAY_US;
            while (waiting_.size() >= 2) {
                const bool behind = dueUs >= 0 && waiting_[1].schedule <= dueUs;
                if (bytes_ + bytes <= targetBytes &&
                    (!behind || waiting_[1].schedule > dueUs - JITTER_US)) break;
                auto victim = behind ? waiting_.begin() : thinnestGap(schedule);
                bytes_ -= victim->bytes;
                waiting_.erase(victim);
            }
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
    // Drop the frame whose removal leaves the smallest time gap. Preserve
    // the front, the incoming (possibly EOS) token and all borrowed buffers.
    typename std::deque<Item>::iterator thinnestGap(int64_t incoming)
    {
        auto best = waiting_.begin() + 1;
        uint64_t smallest = UINT64_MAX;
        for (auto it = best; it != waiting_.end(); ++it) {
            const auto after = it + 1 == waiting_.end() ? incoming : (it + 1)->schedule;
            const auto gap = static_cast<uint64_t>(after) - static_cast<uint64_t>((it - 1)->schedule);
            if (gap < smallest) {
                best = it;
                smallest = gap;
            }
        }
        return best;
    }
    static constexpr int64_t DELAY_US = 3000000;
    static constexpr int64_t JITTER_US = 100000;
    static constexpr size_t REPLAY_BYTES = 384U * 1024U * 1024U;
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
