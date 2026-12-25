// Pure decision tests only. No driver, display, credentials or HAL calls.
#include "policy.h"
#include <cassert>
using namespace panther::spot;
int main()
{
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
