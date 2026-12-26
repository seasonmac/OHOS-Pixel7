// c++ -std=c++17 -Wall -Wextra -Werror tools/camera/nv12_sequence_test.cpp -o /tmp/test-sequence && /tmp/test-sequence
#include "nv12_sequence.h"
#include <cassert>

int main()
{
    nv12::Sequence seq;
    assert(seq.idle() && !seq.complete(123));
    assert(!seq.begin(2, 3, true, 8, true));
    assert(!seq.begin(1, 3, true, 0, true));
    assert(!seq.begin(1, 3, true, 9, true));
    for (uint32_t frame = 1; frame <= 8; ++frame) {
        assert(seq.begin(1, 3, true, 8, true) == frame);
        assert(!seq.begin(1, 3, true, 8, true)); // outstanding request
        assert(!seq.idle());
        assert(seq.complete(10000000000ULL + frame));
        assert(seq.idle());
        assert(!seq.complete(20000000000ULL)); // duplicate completion
        assert(!seq.begin(0, 3, true, 8, true));
        assert(!seq.begin(1, 5, true, 8, true));
        assert(!seq.begin(1, 3, false, 8, true));
        assert(!seq.begin(1, 3, true, 7, true));
        assert(!seq.begin(1, 3, true, 8, false));
    }
    assert(!seq.begin(1, 3, true, 8, true));

    nv12::Sequence single;
    assert(single.begin(0, 3, false, 1, false) == 1);
    assert(!single.idle() && single.complete(1) && single.idle());
    assert(!single.begin(0, 3, false, 1, false));
    assert(!single.begin(0, 3, false, 1, true));

    nv12::Sequence overflow;
    assert(overflow.begin(1, 1, true, 4, true));
    assert(!overflow.complete(UINT64_MAX) && !overflow.idle());
    assert(!overflow.begin(1, 1, true, 4, true));

    for (uint64_t timestamp = 0; timestamp <= 2; ++timestamp) {
        nv12::Sequence invalid;
        assert(invalid.begin(0, 3, false, 1, true) == 1);
        assert(invalid.complete(2));
        assert(invalid.begin(0, 3, false, 1, true) == 2);
        assert(!invalid.complete(timestamp));
        assert(!invalid.begin(0, 3, false, 1, true));
    }
}
