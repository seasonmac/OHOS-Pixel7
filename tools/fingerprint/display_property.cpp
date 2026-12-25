#include "display_property.h"
#include "cp3a_geometry.h"
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>

int main(int argc, char **)
{
    if (argc != 1) return 2;
    int directory = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (directory < 0) return 2;
    panther::fp::Property property{};
    int32_t observed;
    bool ok = panther::GetSensorInfo(directory, {panther::fp::GetPropertyType::SENSOR_INFO}, property, observed);
    close(directory);
    if (!ok) return 3;
    return std::printf("hal_display_type=%d\nstatic_config display_type=%d x=%d y=%d radius_px=%d\n"
                       "sensorInfo=%s\n", observed, observed, CP3A_X, CP3A_Y,
                       CP3A_RADIUS, property.sensorInfo.c_str()) < 0 ? 1 : 0;
}
