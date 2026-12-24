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
