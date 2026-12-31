#pragma once
#include <atomic>
#include <cstdint>

namespace VideoPool {
// One query per fresh successful direct submission. Polling a paused producer
// cannot keep its candidature alive. The 100 ms worker tick may jitter.
class RenderActivity {
    std::atomic<int64_t> last{0};
public:
    void submitted(int64_t now) { last.store(now); }
    bool take(int64_t now) {
        const auto t=last.exchange(0);
        return t>0 && t<=now && now-t<=200000;
    }
};
}
