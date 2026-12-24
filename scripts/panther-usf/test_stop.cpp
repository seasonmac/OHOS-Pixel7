#include <atomic>
#include <cstdint>
#include <cstdlib>
#include "stop_sampling.h"

struct TestChannel {
    uint64_t handle;
    std::atomic<int64_t> period;
};

int main()
{
    TestChannel channel{42, 50000000};
    int calls = 0;
    auto stop = [&](void *api, uint64_t handle) {
        if (api != &channel || handle != 42 || channel.period.load() != 0) std::abort();
        ++calls;
        return calls == 1 ? -5 : 0;
    };
    if (StopChannel(channel, &channel, stop) != -5) return 1;
    if (channel.handle != 42 || channel.period.load() != 50000000) return 2;
    if (StopChannel(channel, &channel, stop) != 0) return 3;
    if (channel.handle || channel.period.load() || calls != 2) return 4;
    return 0;
}
