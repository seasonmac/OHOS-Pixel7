// c++ -std=c++17 -Wall -Wextra -Werror tools/camera/nv12_sequence_test.cpp -o /tmp/test-sequence && /tmp/test-sequence
#include "nv12_sequence.h"
#include "nv12_pool.h"
#include <cassert>

int main()
{
    static_assert(nv12::Sequence::bufferLimit == 8);
#ifdef HWL_KIT_STREAM
    static_assert(nv12::Sequence::frameLimit == 120);
#else
    static_assert(nv12::Sequence::frameLimit == 8);
#endif
    nv12::Sequence seq;
    nv12::Returns pool;
    assert(seq.idle() && !seq.complete(123));
    assert(!seq.begin(2, 3, true, 8, true));
    assert(!seq.begin(1, 3, true, 0, true));
    assert(!seq.begin(1, 3, true, 9, true));
    for (uint32_t frame = 1; frame <= nv12::Sequence::frameLimit; ++frame) {
        assert(seq.begin(1, 3, true, 8, true) == frame);
        assert(!seq.begin(1, 3, true, 8, true)); // outstanding request
        // Reuse IDs 1..8 on every request, including frame numbers > 8.
        pool.Clear();
        assert(pool.Mask() == 0);
        for (unsigned id = 1; id <= 8; ++id) assert(pool.Add(id, 8));
        assert(pool.Mask() == 255 && pool.Complete(8) && !pool.Add(9, 8));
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

    // Exercise maximum reuse even if the HAL advertises just one buffer.
    nv12::Sequence reuse;
    for (unsigned n = 1; n <= nv12::Sequence::frameLimit; ++n) {
        assert(reuse.begin(0, 3, false, 1, true) == n);
        assert(reuse.complete(n));
    }
    assert(!reuse.begin(0, 3, false, 1, true));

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
