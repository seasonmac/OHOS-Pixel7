// Pure decision tests only. No driver, display, credentials or HAL calls.
#include "policy.h"
#include <cassert>
using namespace panther::spot;
int main()
{
    constexpr PixelArea target{540, 1713, 100};
    static_assert(matchesPanelArea(500, 714, 100, target)); // 1713.6 truncates to 1713
    static_assert(!matchesPanelArea(540, 1713, 100, target));
    for (uint32_t n = 0; n <= 1000; ++n) {
        assert(matchesPanelArea(n, 714, 100, target) == (n == 500));
        assert(matchesPanelArea(500, n, 100, target) == (n == 714));
        assert(matchesPanelArea(500, 714, n, target) == (n == 100));
    }
    assert(!matchesPanelArea(UINT32_MAX, 714, 100, target));
    assert(!matchesPanelArea(500, UINT32_MAX, 100, target));
    assert(!matchesPanelArea(500, 714, UINT32_MAX, target));
    assert(!matchesPanelArea(500, 714, 0, {540, 1713, 0}));
    assert(!matchesPanelArea(500, 714, 300, {540, 1713, 300}));
    assert(!matchesPanelArea(1000, 714, 100, {1080, 1713, 100}));
    assert(!matchesPanelArea(500, 1000, 100, {540, 2400, 100}));
    Snapshot base{"On: 1080x2400@90\n", 90, 0, 3000, On, 100, 100000};
    Snapshot s = base;
    assert(evaluate(s, base, 0, false) == Step::Wait);
    ++s.timestamp;
    ++s.sequence;
    assert(evaluate(s, base, 4, false) == Step::Wait);
    ++s.sequence;
    assert(evaluate(s, base, 34, false) == Step::Ready);
    assert(evaluate(s, base, PrepareMs, false) == Step::Close);
    assert(evaluate(s, base, LeaseMs, true) == Step::Close);
    assert(evaluate(s, base, -1, true) == Step::Close);
    auto invalid = s;
    invalid.sequence = 99;
    assert(evaluate(invalid, base, 12, true) == Step::Close);
    invalid = s; invalid.local = Enabling;
    assert(evaluate(invalid, base, 12, false) == Step::Wait);
    assert(evaluate(invalid, base, 12, true) == Step::Close);
    invalid = s; invalid.local = Off;
    assert(evaluate(invalid, base, 12, true) == Step::Close);
    invalid = s; invalid.timeout = 0;
    assert(!eligible(invalid));
    invalid.timeout = 3100;
    assert(!eligible(invalid));
    invalid = s; invalid.global = 1;
    assert(!eligible(invalid));
    invalid = s; invalid.op = 60;
    assert(!eligible(invalid));
    invalid = s; strcpy(invalid.state, "Off\n");
    assert(evaluate(invalid, base, 12, true) == Step::Close);
    strcpy(invalid.state, "On: 1080x2400@60\n");
    assert(evaluate(invalid, base, 12, true) == Step::Close);

    int64_t t = 0;
    auto clock = [&] { return t; };
    auto pause = [&] { t += 10; };
    int writes = 0;
    assert(shutdownVerified([&] { return ++writes >= 2; }, [&] { return t >= 40; }, clock, pause));
    assert(writes == 2 && t == 40);
    t = 0;
    assert(!shutdownVerified([] { return true; }, [] { return false; }, clock, pause));
    assert(t == FailsafeMs + 100);
    t = 0;
    assert(!shutdownVerified([] { return false; }, [] { return true; }, clock, pause));
    assert(t == FailsafeMs + 100);
    assert(!shutdownVerified([] { return true; }, [] { return false; }, [] {return -1;}, pause));
}
