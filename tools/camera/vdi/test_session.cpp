// c++ -std=c++17 -pthread tools/camera/vdi/test_session.cpp -o /tmp/test-camera-session && /tmp/test-camera-session
#include "session.h"
#include <array>
#include <atomic>
#include <cassert>
#include <functional>
#include <memory>
#include <thread>
#include <vector>

using panther::Result;
using Event = std::pair<unsigned, unsigned>;
using Callback = std::shared_ptr<std::function<void()>>;
using Session = panther::Session<Callback>;

static std::vector<Event> requests;
static bool acknowledge = true;
static bool Request(unsigned op, unsigned id)
{
    requests.emplace_back(op, id);
    return acknowledge;
}

int main()
{
    Session session(Request);
    uint64_t token = 0;
    Callback cb(new std::function<void()>([&] {
        // Final reference released after the session mutex was dropped.
        assert(session.CloseAll() == Result::Ok);
    }), [](auto *fn) { (*fn)(); delete fn; });

    assert(session.Close(0) == Result::Closed);
    assert(session.CloseAll() == Result::Ok);
    assert(session.Open(0, nullptr, token) == Result::Invalid);
    assert(session.Open(2, cb, token) == Result::Invalid);
    assert(requests.empty());
    acknowledge = false;
    assert(session.Open(0, cb, token) == Result::Failed);
    assert(!token);
    assert(session.CloseAll() == Result::Ok);
    assert(requests == std::vector<Event>({{1, 0}}));
    requests.clear();

    acknowledge = true;
    assert(session.Open(0, cb, token) == Result::Ok);
    uint64_t other = 0;
    assert(session.Open(0, cb, other) == Result::Busy);
    assert(session.Open(1, cb, other) == Result::Busy);
    assert(!other);
    assert(session.CloseAll() == Result::Ok);
    assert(session.Open(1, cb, other) == Result::Ok);
    assert(other != token);
    assert(session.Close(token) == Result::Closed);
    std::weak_ptr<std::function<void()>> weak = cb;
    cb.reset();
    assert(!weak.expired());
    acknowledge = false;
    assert(session.Close(other) == Result::Failed);
    assert(weak.expired());
    assert(session.Close(other) == Result::Closed);
    assert(session.CloseAll() == Result::Ok);
    assert(requests == std::vector<Event>({{1, 0}, {2, 0}, {1, 1}, {2, 1}}));

    requests.clear();
    acknowledge = true;
    cb = std::make_shared<std::function<void()>>();
    std::array<uint64_t, 8> tokens{};
    std::atomic<unsigned> opened{0}, closed{0};
    std::vector<std::thread> threads;
    for (auto &value : tokens) {
        threads.emplace_back([&session, &value, &cb, &opened] {
            auto ret = session.Open(1, cb, value);
            if (ret == Result::Ok) {
                ++opened;
            } else {
                assert(ret == Result::Busy);
            }
        });
    }
    for (auto &thread : threads) thread.join();
    assert(opened == 1);
    threads.clear();
    uint64_t owner = 0;
    for (auto value : tokens) owner |= value;
    for (int i = 0; i < 8; ++i) {
        threads.emplace_back([&] {
            auto ret = session.Close(owner);
            if (ret == Result::Ok) {
                ++closed;
            } else {
                assert(ret == Result::Closed);
            }
        });
    }
    for (auto &thread : threads) thread.join();
    assert(closed == 1);
    assert(requests == std::vector<Event>({{1, 1}, {2, 1}}));
}
