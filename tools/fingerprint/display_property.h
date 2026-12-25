#pragma once
#include <v2_0/fingerprint_auth_types.h>
#include "display_sensor.h"

namespace panther {
namespace fp = OHOS::HDI::FingerprintAuth::V2_0;

inline bool SensorInfoOnly(const std::vector<int32_t>& keys)
{
    return keys.size() == 1 && keys.front() == fp::GetPropertyType::SENSOR_INFO;
}

// Construct the actual HDI Property in the caller's own libc++ ABI. Only
// fixed-width scalars and a bounded JSON string cross the library boundary.
inline bool GetSensorInfo(int directory, const std::vector<int32_t>& keys,
                          fp::Property& result, int32_t& observed)
{
    observed = -1;
    result = {};
    if (!SensorInfoOnly(keys)) return false;
    panther_sensor_info info{};
    if (panther_read_sensor_info(directory, &info) != 0) return false;
    result.sensorInfo = info.sensor_info;
    observed = info.selector;
    return true;
}
}
