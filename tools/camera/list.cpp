// Enumerate the framework's device list without opening a camera or logging IDs.
#include <stdint.h>
#include <stdio.h>
#include <ohcamera/camera.h>
#include <ohcamera/camera_manager.h>

int main(void)
{
    Camera_Manager *manager = NULL;
    Camera_Device *devices = NULL;
    uint32_t count = 0, front = 0, back = 0;
    Camera_ErrorCode rc = OH_Camera_GetCameraManager(&manager);
    printf("manager=%d\n", rc);
    if (rc != CAMERA_OK || !manager) return 1;
    rc = OH_CameraManager_GetSupportedCameras(manager, &devices, &count);
    printf("list=%d count=%u\n", rc, count);
    if (rc == CAMERA_OK && devices) {
        for (uint32_t i = 0; i < count; ++i) {
#ifdef CHECK_PREVIEW
            Camera_OutputCapability *caps = nullptr;
            auto query = OH_CameraManager_GetSupportedCameraOutputCapability(manager, &devices[i], &caps);
            bool match = false;
            if (query == CAMERA_OK && caps && caps->previewProfiles) {
                for (uint32_t j = 0; j < caps->previewProfilesSize; ++j) {
                    const auto *profile = caps->previewProfiles[j];
                    if (profile && profile->format == CAMERA_FORMAT_YUV_420_SP &&
                        profile->size.width == 640 && profile->size.height == 480) match = true;
                }
            }
            printf("camera=%u query=%d preview640=%d\n", i, query, match);
            if (caps && OH_CameraManager_DeleteSupportedCameraOutputCapability(manager, caps) != CAMERA_OK)
                match = false;
            if (!match) continue;
#endif
            front += devices[i].cameraPosition == CAMERA_POSITION_FRONT;
            back += devices[i].cameraPosition == CAMERA_POSITION_BACK;
        }
        printf("front=%u back=%u\n", front, back);
        rc = OH_CameraManager_DeleteSupportedCameras(manager, devices, count);
    }
    Camera_ErrorCode end = OH_Camera_DeleteCameraManager(manager);
    printf("release=%d\n", end);
    if (rc != CAMERA_OK || end != CAMERA_OK) return 2;
    return front && back ? 0 : 3;
}
