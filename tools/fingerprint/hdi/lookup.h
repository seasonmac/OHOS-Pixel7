#pragma once
#include <cstddef>

namespace panther {
// Some Panther services have no descriptor index. Only allow an exact
// service-name fallback after both enumeration calls succeeded.
enum class Lookup { Absent, VerifyVersion, Inconsistent };
constexpr Lookup classify(long listed, long matches, std::size_t total)
{
    if (listed == 0 && matches == 0) return Lookup::Absent;
    if (listed == 1 && ((matches == 1 && total > 0) || (matches == 0 && total == 0))) {
        return Lookup::VerifyVersion;
    }
    return Lookup::Inconsistent;
}
static_assert(classify(1, 0, 0) == Lookup::VerifyVersion);
static_assert(classify(1, 1, 1) == Lookup::VerifyVersion);
static_assert(classify(0, 0, 0) == Lookup::Absent);
static_assert(classify(0, 1, 1) == Lookup::Inconsistent);
static_assert(classify(1, 0, 1) == Lookup::Inconsistent);
static_assert(classify(2, 1, 1) == Lookup::Inconsistent);
}
