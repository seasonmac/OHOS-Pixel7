#include "display_property.h"
#include <cstdio>

extern "C" int print_display_property(int32_t observed)
{
    panther::fp::Property property{};
    if (!panther::DisplayProperty(observed, {panther::fp::GetPropertyType::SENSOR_INFO}, property))
        return 1;
    return std::printf("sensorInfo=%s\n", property.sensorInfo.c_str()) < 0 ? 1 : 0;
}
