#pragma once
#include <cstdint>
#include <cstddef>
#include <deque>
#include <map>
#include <optional>
#include <vector>

namespace VideoPool {
struct AnnexHeaders {
    struct Slice {
        bool idr = false;
        unsigned pictures = 0;
    };
    std::vector<uint8_t> sps, pps;
    bool ready() const { return !sps.empty() && !pps.empty(); }

    // C89 accepts Annex B only. Count first_mb_in_slice==0, not the number of slices.
    Slice scan(const uint8_t *p, size_t n)
    {
        Slice result;
        size_t start = n, payload = n;
        auto visit = [&](size_t end) {
            if (payload >= end || end - payload < 2) return;
            unsigned type = p[payload] & 31U;
            if ((type == 7 || type == 8) && end - start < 65536) {
                (type == 7 ? sps : pps).assign(p + start, p + end);
            }
            if ((type == 1 || type == 5) && (p[payload + 1] & 0x80)) {
                ++result.pictures;
                if (type == 5) result.idr = true;
            }
        };
        for (size_t i = 2; i + 1 < n; ++i) {
            if (p[i] != 1 || p[i - 1] || p[i - 2]) continue;
            size_t next = i >= 3 && !p[i - 3] ? i - 3 : i - 2;
            visit(next);
            start = next;
            payload = i + 1;
        }
        visit(n);
        return result;
    }
};

class Matcher {
    struct Decision {
        int64_t pts;
        std::optional<bool> show;
        uint64_t digest = 0;
    };
    std::map<int64_t, Decision> pending_;
    std::deque<int64_t> order_;
    int64_t last_ = INT64_MIN;
public:
    bool input(int64_t tag, int64_t pts)
    {
        if (tag <= 0 || pending_.size() >= 192 || pts <= last_) return false;
        for (const auto &x : pending_) if (x.second.pts == pts) return false;
        return pending_.emplace(tag, Decision{pts, {}}).second;
    }

    // Only the IDR that opened this decoder can be recovered without a driver cookie.
    // Its input PTS is unique. No output has been consumed, and the first primary
    // decision must be for that exact AU before a secondary frame may match.
    bool idr(int64_t first, int64_t pts, bool primarySide) const
    {
        if (last_ != INT64_MIN || pending_.empty() || pending_.begin()->first != first ||
            pending_.begin()->second.pts != pts) return false;
        const auto &decision = pending_.begin()->second;
        if (primarySide) return !decision.show.has_value() && order_.empty();
        return decision.show.has_value() && !order_.empty() && order_.front() == first;
    }

    int64_t recover(int64_t pts, bool primarySide) const
    {
        int64_t found = 0;
        for (const auto &x : pending_) {
            if (x.second.pts != pts) continue;
            if (found || x.second.show.has_value() == primarySide) return 0;
            found = x.first;
        }
        if (!primarySide && (order_.empty() || order_.front() != found)) return 0;
        return found;
    }

    bool primary(int64_t tag, int64_t pts, bool show, uint64_t digest)
    {
        auto it = pending_.find(tag);
        if (it == pending_.end() || it->second.pts != pts || it->second.show.has_value()) return false;
        if (!digest) return false;
        it->second.digest = digest;
        it->second.show = show;
        order_.push_back(tag);
        return true;
    }

    std::optional<bool> consume(int64_t tag, int64_t pts, uint64_t digest)
    {
        auto it = pending_.find(tag);
        if (order_.empty() || order_.front() != tag || it == pending_.end() ||
            pts <= last_ || it->second.pts != pts || !it->second.show.has_value()) return {};
        if (!digest || digest != it->second.digest) return {};
        auto result = it->second.show;
        last_ = pts;
        order_.pop_front();
        pending_.erase(it);
        return result;
    }
};
}
