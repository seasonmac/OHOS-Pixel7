// c++ -std=c++17 -pthread tools/camera/vdi/test_callback.cpp -o /tmp/test-camera-callback && /tmp/test-camera-callback
#include "callback_state.h"
#include <atomic>
#include <cassert>
#include <memory>
#include <thread>
#include <vector>

using panther::Sensors;
struct Host {};
struct Callback;
using Slot = panther::CallbackState<std::shared_ptr<Callback>>;

struct Callback {
    Slot &slot;
    std::shared_ptr<Host> host;
    Callback(Slot &registry, const std::shared_ptr<Host> &owner) : slot(registry), host(owner) {}
    ~Callback()
    {
        // Reentry would deadlock if replacement or teardown released us under lock.
        assert(!slot.Observe(Sensors::Unknown));
    }
};

int main()
{
    Slot slot;
    auto owner = std::make_shared<Host>();
    auto first = std::make_shared<Callback>(slot, owner);
    std::weak_ptr<Callback> weakFirst = first;
    assert(slot.Register(first));
    first.reset();
    assert(!weakFirst.expired());
    assert(!slot.Register(nullptr));
    assert(!slot.Observe(Sensors::Absent)); // No ID map yet.
    slot.Enumerated();
    assert(!slot.Observe(Sensors::Unknown));
    assert(!slot.Observe(Sensors::Present));
    auto second = std::make_shared<Callback>(slot, owner);
    std::weak_ptr<Callback> weakSecond = second;
    assert(slot.Register(second));
    assert(weakFirst.expired());
    second.reset();
    std::atomic<unsigned> notifications{0};
    std::vector<std::thread> readers;
    for (unsigned i = 0; i < 8; ++i) {
        readers.emplace_back([&] {
            if (auto cb = slot.Observe(Sensors::Absent)) {
                assert(cb == weakSecond.lock());
                ++notifications;
            }
        });
    }
    for (auto &reader : readers) {
        reader.join();
    }
    assert(notifications == 1);
    assert(!slot.Observe(Sensors::Present));
    assert(!slot.Observe(Sensors::Absent));
    slot.Enumerated();
    slot.Reset();
    assert(weakSecond.expired());
    assert(owner.use_count() == 1);
    assert(slot.Register(std::make_shared<Callback>(slot, owner)));
    assert(!slot.Observe(Sensors::Absent)); // No enumeration carried across reload.
    slot.Reset();
    assert(owner.use_count() == 1);
}
