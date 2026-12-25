// Only used by the explicit 64sdr, 64pq and 64hlg test surfaces.
#include <native_window/external_window.h>

#define HDR_LOG(...) OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevHDR", __VA_ARGS__)

static int hasExtension(VkPhysicalDevice gpu, const char *name) {
  // Enumerate on the heap. The default OHOS pthread stack does not fit
  // a fixed array of 256 VkExtensionProperties plus the render function.
  uint32_t count = 0;
  VkResult rc = gpu ? vkEnumerateDeviceExtensionProperties(gpu, NULL, &count, NULL)
                    : vkEnumerateInstanceExtensionProperties(NULL, &count, NULL);
  if (rc != VK_SUCCESS || count == 0)
    return rc == VK_SUCCESS ? 0 : -1;
  VkExtensionProperties *extensions = calloc(count, sizeof(*extensions));
  if (!extensions)
    return -1;
  rc = gpu ? vkEnumerateDeviceExtensionProperties(gpu, NULL, &count, extensions)
           : vkEnumerateInstanceExtensionProperties(NULL, &count, extensions);
  int found = 0;
  if (rc == VK_SUCCESS) {
    for (uint32_t i = 0; i < count; i++)
      if (!strcmp(extensions[i].extensionName, name))
        found = 1;
  }
  free(extensions);
  return rc == VK_SUCCESS ? found : -1;
}

static void logSpace(void *window, VkColorSpaceKHR space, unsigned frame) {
  OH_NativeBuffer_ColorSpace actual = OH_COLORSPACE_NONE;
  int rc = OH_NativeWindow_GetColorSpace(window, &actual);
  OH_NativeBuffer_ColorSpace expected = OH_COLORSPACE_SRGB_FULL;
  if (space == VK_COLOR_SPACE_HDR10_ST2084_EXT)
    expected = OH_COLORSPACE_BT2020_PQ_FULL;
  if (space == VK_COLOR_SPACE_HDR10_HLG_EXT)
    expected = OH_COLORSPACE_BT2020_HLG_FULL;
  HDR_LOG("frame=%{public}u space=%{public}u expected=%{public}u native=%{public}u rc=%{public}d",
          frame, space, expected, actual, rc);
}

static void hdrPattern(VkCommandBuffer cmd, unsigned frame) {
  // Compare identical encoded levels, not identical luminance. Limit PQ to 0.58.
  const float gray[] = {0.08f, 0.18f, 0.30f, 0.44f, 0.58f};
  for (int k = 0; k < 6; k++) {
    float v = k == 5 ? gray[(frame / 30) % 5] : gray[k];
    VkClearAttachment a = {.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT,
                           .clearValue.color.float32 = {v, v, v, 1.f}};
    VkClearRect r = {.rect = {{216*k, 0}, {216, 2292}}, .layerCount = 1};
    if (k == 5)
      r.rect = (VkRect2D){{480, 1600}, {120, 120}};
    vkCmdClearAttachments(cmd, 1, &a, 1, &r);
  }
}
