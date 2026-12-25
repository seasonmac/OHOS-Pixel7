#pragma once
#include <v2_0/fingerprint_auth_types.h>
#include "cp3a_geometry.h"

namespace panther {
namespace fp = OHOS::HDI::FingerprintAuth::V2_0;

// An internal adapter for the generated HDI type, not a registered executor.
// Deliberately has no user, template list or ability to return auth state.
inline bool DisplayProperty(int32_t observed, const std::vector<int32_t>& keys, fp::Property& result)
{
    result = {};
    if (keys.size() != 1 || keys.front() != fp::GetPropertyType::SENSOR_INFO ||
        observed != CP3A_PANTHER_SELECTOR) return false;
    result.sensorInfo = CP3A_WIDGET_INFO;
    return true;
}
}
