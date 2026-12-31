// One XComponent, one render thread. Keep the final buffer displayed until
// teardown.
#define VK_USE_PLATFORM_OHOS
#include <ace/xcomponent/native_interface_xcomponent.h>
#include <hilog/log.h>
#include <napi/native_api.h>
#include <native_vsync/native_vsync.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <vulkan/vulkan.h>
#if HDR_PROBE
#include "hdr_probe.h"
void logLastBuffer(OHNativeWindow *window);
#endif

#define LOG(...)                                                               \
  OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevPresent", __VA_ARGS__)
#define CHECK(x)                                                               \
  do {                                                                         \
    int res = (x);                                                             \
    if (res != 0) {                                                            \
      LOG("failed line=%{public}d result=%{public}d", __LINE__, res);          \
      goto done;                                                               \
    }                                                                          \
  } while (0)
#define NEED(x) CHECK(!(x))
#define S(x) .sType = VK_STRUCTURE_TYPE_##x
#define LIMIT 16
#if QUEUE_PROBE
int inspectFrame(unsigned frame);
static int queueResult;
#else
static pthread_t thread;
#endif
static atomic_bool stop;
#if !QUEUE_PROBE
static bool running;
#endif
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t finished = PTHREAD_COND_INITIALIZER;
static sem_t tick;
#if PACE_PROBE
#include "pacing.h"
#else
static void signalFrame(long long stamp, void *data) {
  (void)stamp;
  (void)data;
  sem_post(&tick);
}
#endif
static struct {
  void *window;
  uint32_t width, height;
  VkFormat format;
  VkColorSpaceKHR space;
  int ramp;
#if PACE_PROBE
  uint32_t requestedImages;
#endif
} target;
static uint64_t now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000000ULL + t.tv_nsec / 1000;
}

#if VK_SOAK
static int compare_us(const void *a, const void *b) {
  uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
  return (x > y) - (x < y);
}
#endif

#if AV_CLOCK
#include "audio_clock.h"
#endif

static void *render(void *unused) {
#if AV_CLOCK
  SilentClock audio = {0};
#endif
  (void)unused;
  OH_NativeVSync *vs = NULL;
  bool initialized = false;
  VkInstance inst = 0;
  VkSurfaceKHR surface = 0;
  VkDevice d = 0;
  VkSwapchainKHR chain = 0;
  VkRenderPass pass = 0;
  VkShaderModule shaders[2] = {0};
  VkPipelineLayout layout = 0;
  VkPipeline pipeline = 0;
  VkCommandPool pool = 0;
  VkImageView views[LIMIT] = {0};
  VkFramebuffer fbs[LIMIT] = {0};
  VkSemaphore ready = 0, rendered[LIMIT] = {0};
  VkFence fence = 0;
  uint64_t start = now();
  const char *ext[] = {VK_KHR_SURFACE_EXTENSION_NAME,
                       VK_OHOS_SURFACE_EXTENSION_NAME,
                       VK_EXT_SWAPCHAIN_COLOR_SPACE_EXTENSION_NAME};
#if HDR_PROBE
  int spaces = target.ramp ? hasExtension(NULL, ext[2]) : 0;
  NEED(spaces >= 0);
#else
  int spaces = 0;
#endif
  VkInstanceCreateInfo ic = {S(INSTANCE_CREATE_INFO),
                             .enabledExtensionCount = 2 + spaces,
                             .ppEnabledExtensionNames = ext};
  CHECK(vkCreateInstance(&ic, NULL, &inst));
  VkSurfaceCreateInfoOHOS sc = {S(SURFACE_CREATE_INFO_OHOS),
                                .window = target.window};
  PFN_vkCreateSurfaceOHOS create =
      (PFN_vkCreateSurfaceOHOS)vkGetInstanceProcAddr(inst,
                                                     "vkCreateSurfaceOHOS");
  NEED(create);
  CHECK(create(inst, &sc, NULL, &surface));
  VkPhysicalDevice gpu;
  uint32_t n = 1;
  CHECK(vkEnumeratePhysicalDevices(inst, &n, &gpu));
  NEED(n);
  VkPhysicalDeviceProperties prop;
  vkGetPhysicalDeviceProperties(gpu, &prop);
  LOG("gpu=%{public}s target=%{public}ux%{public}u", prop.deviceName,
      target.width, target.height);
  NEED(strstr(prop.deviceName, "Mali-G710"));
  VkQueueFamilyProperties families[LIMIT];
  n = LIMIT;
  vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, families);
  uint32_t q = 0;
  for (; q < n; q++) {
    VkBool32 ok = 0;
    CHECK(vkGetPhysicalDeviceSurfaceSupportKHR(gpu, q, surface, &ok));
    if (ok && (families[q].queueFlags & VK_QUEUE_GRAPHICS_BIT))
      break;
  }
  NEED(q < n);
  float priority = 1;
  VkDeviceQueueCreateInfo qi = {S(DEVICE_QUEUE_CREATE_INFO),
                                .queueFamilyIndex = q, .queueCount = 1,
                                .pQueuePriorities = &priority};
  const char *swap[] = {VK_KHR_SWAPCHAIN_EXTENSION_NAME, VK_EXT_HDR_METADATA_EXTENSION_NAME};
#if HDR_PROBE
  int meta = target.ramp ? hasExtension(gpu, swap[1]) : 0;
  if (target.ramp)
    HDR_LOG("extensions space=%{public}d metadata=%{public}d", spaces, meta);
  NEED(meta >= 0);
#else
  int meta = 0;
#endif
  VkDeviceCreateInfo di = {S(DEVICE_CREATE_INFO), .queueCreateInfoCount = 1,
                           .pQueueCreateInfos = &qi, .enabledExtensionCount = 1 + meta,
                           .ppEnabledExtensionNames = swap};
  CHECK(vkCreateDevice(gpu, &di, NULL, &d));
  VkQueue queue;
  vkGetDeviceQueue(d, q, 0, &queue);
  VkSurfaceCapabilitiesKHR caps;
  CHECK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(gpu, surface, &caps));
  VkSurfaceFormatKHR formats[64];
  n = 64;
  CHECK(vkGetPhysicalDeviceSurfaceFormatsKHR(gpu, surface, &n, formats));
  uint32_t f = n;
  for (uint32_t i = 0; i < n; ++i) {
    OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevFormat",
                 "format=%{public}u space=%{public}u", formats[i].format, formats[i].colorSpace);
    if (formats[i].format == target.format &&
        formats[i].colorSpace == target.space)
      f = i;
  }
  NEED(f < n);
  VkExtent2D size = caps.currentExtent;
  if (size.width == UINT32_MAX)
    size = (VkExtent2D){target.width, target.height};
  NEED(size.width && size.height &&
       (caps.supportedUsageFlags & VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT));
  uint32_t count = caps.minImageCount + (MIN_IMAGES ? 0 : 1);
#if PACE_PROBE
  if (target.requestedImages) {
    NEED(target.requestedImages >= caps.minImageCount &&
         (!caps.maxImageCount || target.requestedImages <= caps.maxImageCount));
    count = target.requestedImages;
  }
#endif
  if (caps.maxImageCount && count > caps.maxImageCount)
    count = caps.maxImageCount;
  VkSwapchainCreateInfoKHR ci = {
      S(SWAPCHAIN_CREATE_INFO_KHR),
      .surface = surface,
      .minImageCount = count,
      .imageFormat = formats[f].format,
      .imageColorSpace = formats[f].colorSpace,
      .imageExtent = size,
      .imageArrayLayers = 1,
      .imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT,
      .imageSharingMode = VK_SHARING_MODE_EXCLUSIVE,
      .preTransform = caps.currentTransform,
      .compositeAlpha =
          caps.supportedCompositeAlpha & -caps.supportedCompositeAlpha,
      .presentMode = VK_PRESENT_MODE_FIFO_KHR,
      .clipped = VK_TRUE};
  CHECK(vkCreateSwapchainKHR(d, &ci, NULL, &chain));
#if HDR_PROBE
  if (target.ramp) {
    NEED(size.width == 1080 && size.height == 2292);
    logSpace(target.window, target.space, 0);
    if (meta && target.space != VK_COLOR_SPACE_SRGB_NONLINEAR_KHR) {
      PFN_vkSetHdrMetadataEXT set = (PFN_vkSetHdrMetadataEXT)vkGetDeviceProcAddr(d, "vkSetHdrMetadataEXT");
      NEED(set);
      VkHdrMetadataEXT metadata = {S(HDR_METADATA_EXT),
          .displayPrimaryRed = {0.708f, 0.292f}, .displayPrimaryGreen = {0.170f, 0.797f},
          .displayPrimaryBlue = {0.131f, 0.046f}, .whitePoint = {0.3127f, 0.3290f},
          .maxLuminance = 1000.f, .minLuminance = 0.005f,
          .maxContentLightLevel = 1000.f, .maxFrameAverageLightLevel = 400.f};
      set(d, 1, &chain, &metadata);
      HDR_LOG("metadata called");
    }
  }
#endif
  VkImage images[LIMIT];
  n = LIMIT;
  CHECK(vkGetSwapchainImagesKHR(d, chain, &n, images));
  LOG("swap=%{public}ux%{public}u format=%{public}u images=%{public}u",
      size.width, size.height, ci.imageFormat, n);
  VkAttachmentDescription color = {
      .format = ci.imageFormat,
      .samples = VK_SAMPLE_COUNT_1_BIT,
      .loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
      .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
      .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
      .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
      .finalLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR};
  VkAttachmentReference ref = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
  VkSubpassDescription sub = {.pipelineBindPoint =
                                  VK_PIPELINE_BIND_POINT_GRAPHICS,
                              .colorAttachmentCount = 1,
                              .pColorAttachments = &ref};
  VkSubpassDependency dep = {
      .srcSubpass = VK_SUBPASS_EXTERNAL,
      .srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
      .dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
      .dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT};
  VkRenderPassCreateInfo pi = {S(RENDER_PASS_CREATE_INFO), .attachmentCount = 1,
                               .pAttachments = &color,     .subpassCount = 1,
                               .pSubpasses = &sub,         .dependencyCount = 1,
                               .pDependencies = &dep};
  CHECK(vkCreateRenderPass(d, &pi, NULL, &pass));
  VkSemaphoreCreateInfo sem = {S(SEMAPHORE_CREATE_INFO)};
  CHECK(vkCreateSemaphore(d, &sem, NULL, &ready));
  for (uint32_t i = 0; i < n; i++) {
    VkImageViewCreateInfo vi = {
        S(IMAGE_VIEW_CREATE_INFO), .image = images[i],
        .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = ci.imageFormat,
        .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    CHECK(vkCreateImageView(d, &vi, NULL, &views[i]));
    VkFramebufferCreateInfo fi = {S(FRAMEBUFFER_CREATE_INFO),
                                  .renderPass = pass,
                                  .attachmentCount = 1,
                                  .pAttachments = &views[i],
                                  .width = size.width,
                                  .height = size.height,
                                  .layers = 1};
    CHECK(vkCreateFramebuffer(d, &fi, NULL, &fbs[i]));
    CHECK(vkCreateSemaphore(d, &sem, NULL, &rendered[i]));
  }
  static const uint32_t vert[] =
#include "vert.inc"
      ;
  static const uint32_t frag[] =
#include "frag.inc"
      ;
  VkPipelineShaderStageCreateInfo stages[2];
  for (int i = 0; i < 2; i++) {
    VkShaderModuleCreateInfo sh = {S(SHADER_MODULE_CREATE_INFO),
                                   .codeSize = i ? sizeof frag : sizeof vert,
                                   .pCode = i ? frag : vert};
    CHECK(vkCreateShaderModule(d, &sh, NULL, &shaders[i]));
    stages[i] = (VkPipelineShaderStageCreateInfo){
        S(PIPELINE_SHADER_STAGE_CREATE_INFO),
        .stage = i ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT,
        .module = shaders[i], .pName = "main"};
  }
  VkPushConstantRange range = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 4};
  VkPipelineLayoutCreateInfo li = {S(PIPELINE_LAYOUT_CREATE_INFO),
                                   .pushConstantRangeCount = 1,
                                   .pPushConstantRanges = &range};
  CHECK(vkCreatePipelineLayout(d, &li, NULL, &layout));
  VkPipelineVertexInputStateCreateInfo vertex = {
      S(PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO)};
  VkPipelineInputAssemblyStateCreateInfo assembly = {
      S(PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO),
      .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
  VkViewport vp = {0, 0, size.width, size.height, 0, 1};
  VkRect2D rect = {{0, 0}, size};
  VkPipelineViewportStateCreateInfo viewport = {
      S(PIPELINE_VIEWPORT_STATE_CREATE_INFO), .viewportCount = 1,
      .pViewports = &vp, .scissorCount = 1, .pScissors = &rect};
  VkPipelineRasterizationStateCreateInfo raster = {
      S(PIPELINE_RASTERIZATION_STATE_CREATE_INFO), .lineWidth = 1};
  VkPipelineMultisampleStateCreateInfo ms = {
      S(PIPELINE_MULTISAMPLE_STATE_CREATE_INFO),
      .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT};
  VkPipelineColorBlendAttachmentState mask = {.colorWriteMask = 15};
  VkPipelineColorBlendStateCreateInfo blend = {
      S(PIPELINE_COLOR_BLEND_STATE_CREATE_INFO), .attachmentCount = 1,
      .pAttachments = &mask};
  VkGraphicsPipelineCreateInfo gp = {S(GRAPHICS_PIPELINE_CREATE_INFO),
                                     .stageCount = 2,
                                     .pStages = stages,
                                     .pVertexInputState = &vertex,
                                     .pInputAssemblyState = &assembly,
                                     .pViewportState = &viewport,
                                     .pRasterizationState = &raster,
                                     .pMultisampleState = &ms,
                                     .pColorBlendState = &blend,
                                     .layout = layout,
                                     .renderPass = pass};
  CHECK(vkCreateGraphicsPipelines(d, 0, 1, &gp, NULL, &pipeline));
  VkCommandPoolCreateInfo cp = {
      S(COMMAND_POOL_CREATE_INFO),
      .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT,
      .queueFamilyIndex = q};
  CHECK(vkCreateCommandPool(d, &cp, NULL, &pool));
  VkCommandBufferAllocateInfo alloc = {S(COMMAND_BUFFER_ALLOCATE_INFO),
                                       .commandPool = pool,
                                       .commandBufferCount = 1};
  VkCommandBuffer cmd;
  CHECK(vkAllocateCommandBuffers(d, &alloc, &cmd));
  VkFenceCreateInfo fc = {S(FENCE_CREATE_INFO)};
  CHECK(vkCreateFence(d, &fc, NULL, &fence));
  CHECK(sem_init(&tick, 0, 0));
  initialized = true;
#if !QUEUE_PROBE
  vs = OH_NativeVSync_Create("DevPresent", 10);
  NEED(vs);
#endif
#if AV_CLOCK
  CHECK(prepareClock(&audio));
#endif
#if VK_SOAK
  uint64_t previous = 0, intervals[300];
  for (uint32_t j = 0; j < 18000; j++) {
#else
  uint64_t times[480];
  for (uint32_t j = 0; j < 480; j++) {
#endif
    uint32_t i;
#if PACE_PROBE
    timings[j].begin = now();
    bool acquiredFirst = false;
#endif
    // Ordinary scans alternate policies. Continuous and A/V runs pace every frame.
#if !VK_SOAK && !AV_CLOCK
    if (j >= 120 && j < 360)
#endif
    {
      struct timespec deadline;
      CHECK(clock_gettime(CLOCK_REALTIME, &deadline));
      deadline.tv_sec++;
#if PACE_PROBE
      if (pacing != NEXT_TICK || j == 120)
        CHECK(requestTick(vs));
      if (pacing == ACQUIRE_FIRST) {
        uint64_t t = now();
        CHECK(vkAcquireNextImageKHR(d, chain, 2000000000ULL, ready, 0, &i));
        timings[j].acquireUs = now() - t;
        acquiredFirst = true;
      }
#elif !AV_CLOCK || AUDIO_OVERLAP
      CHECK(OH_NativeVSync_RequestFrame(vs, signalFrame, NULL));
#endif
#if AV_CLOCK
      // In the control run, defer the VSync request until audio has started.
      if (j == AUDIO_DELAY_FRAMES) {
        CHECK(launchAudio(&audio));
        LOG("audio_start=%{public}u", j);
      }
#endif
#if AV_CLOCK && !AUDIO_OVERLAP
      CHECK(OH_NativeVSync_RequestFrame(vs, signalFrame, NULL));
#endif
      CHECK(sem_timedwait(&tick, &deadline));
    }
    if (atomic_load(&stop))
      goto done;
#if PACE_PROBE
    if (pacing == NEXT_TICK && j >= 120 && j < 359)
      CHECK(requestTick(vs));
    timings[j].ticked = now();
    if (!acquiredFirst)
#endif
    {
      CHECK(vkAcquireNextImageKHR(d, chain, 2000000000ULL, ready, 0, &i));
    }
#if PACE_PROBE
    timings[j].acquired = now();
    if (!acquiredFirst)
      timings[j].acquireUs = timings[j].acquired - timings[j].ticked;
#endif
    CHECK(vkResetCommandBuffer(cmd, 0));
    VkCommandBufferBeginInfo begin = {S(COMMAND_BUFFER_BEGIN_INFO)};
    CHECK(vkBeginCommandBuffer(cmd, &begin));
    VkRenderPassBeginInfo rp = {S(RENDER_PASS_BEGIN_INFO), .renderPass = pass,
                                .framebuffer = fbs[i], .renderArea = rect};
    vkCmdBeginRenderPass(cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
    uint32_t marker = j % 120;
    vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, 4,
                       &marker);
    vkCmdDraw(cmd, 3, 1, 0, 0);
#if SCAN_IDS
    // Complementary ten-bit words, including a fixed leading one.
    // Visible at scanout row 1200 with or without status bar insets.
    uint32_t code = 512u | (j % 480 + 1);
    code |= (code ^ 1023u) << 10;
    for (int bit = 0; bit < 20; bit++) {
      float level = (float)((code >> bit) & 1u);
      VkClearAttachment a = {
          .aspectMask = VK_IMAGE_ASPECT_COLOR_BIT,
          .clearValue.color.float32 = {level, level, level, 1.0f}};
      VkClearRect r = {.rect = {{140 + 40 * bit, 1000}, {40, 300}},
                       .layerCount = 1};
      vkCmdClearAttachments(cmd, 1, &a, 1, &r);
    }
#endif
#if GRAY_RAMP
    // Use non-endpoint linear values to distinguish sRGB attachment encoding.
    static const float gray[] = {0.02f, 0.10f, 0.25f, 0.50f, 0.75f};
    for (int k = 0; k < 5; ++k) {
      float v = gray[k];
      VkClearAttachment a = {.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT,
                             .clearValue.color.float32 = {v, v, v, 1.0f}};
      VkClearRect r = {.rect = {{40 + 200 * k, 710}, {200, 240}}, .layerCount = 1};
      vkCmdClearAttachments(cmd, 1, &a, 1, &r);
    }
#endif
#if HDR_PROBE
    if (target.ramp)
      hdrPattern(cmd, j);
#endif
    vkCmdEndRenderPass(cmd);
    CHECK(vkEndCommandBuffer(cmd));
    VkPipelineStageFlags wait = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    VkSubmitInfo submit = {S(SUBMIT_INFO),
                           .waitSemaphoreCount = 1,
                           .pWaitSemaphores = &ready,
                           .pWaitDstStageMask = &wait,
                           .commandBufferCount = 1,
                           .pCommandBuffers = &cmd,
                           .signalSemaphoreCount = 1,
                           .pSignalSemaphores = &rendered[i]};
    CHECK(vkQueueSubmit(queue, 1, &submit, fence));
#if PACE_PROBE
    timings[j].submitted = now();
#endif
    VkPresentInfoKHR present = {S(PRESENT_INFO_KHR),
                                .waitSemaphoreCount = 1,
                                .pWaitSemaphores = &rendered[i],
                                .swapchainCount = 1,
                                .pSwapchains = &chain,
                                .pImageIndices = &i};
    CHECK(vkQueuePresentKHR(queue, &present));
#if VK_SOAK
    uint64_t elapsed = now() - start;
    if (j == 0)
      LOG("first_us=%{public}llu", (unsigned long long)elapsed);
    else
      intervals[(j - 1) % 300] = elapsed - previous;
    previous = elapsed;
    if ((j + 1) % 300 == 0) {
      int n = j == 299 ? 299 : 300;
      uint64_t *batch = intervals;
      // Slot 299 holds the transition into each block after the first.
      qsort(batch, n, sizeof(*batch), compare_us);
      int slow = 0, stalls = 0;
      for (int k = 0; k < n; k++) {
        slow += batch[k] > 25000;
        stalls += batch[k] > 50000;
      }
      LOG("batch=%{public}u us=%{public}llu p95=%{public}llu max=%{public}llu slow=%{public}d stalls=%{public}d",
          j + 1, (unsigned long long)elapsed,
          (unsigned long long)batch[(95*n+99)/100-1],
          (unsigned long long)batch[n-1], slow, stalls);
    }
#else
    times[j] = now() - start;
#if PACE_PROBE
    timings[j].returned = times[j] + start;
#endif
#if AV_CLOCK
    if ((j+1) % 12 == 0 && j >= AUDIO_DELAY_FRAMES+5)
      CHECK(readClock(&audio, j+1));
#endif
#endif
    if (j == 0 || j == 120)
      OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevLife", "frame=%{public}u", j + 1);
    CHECK(vkWaitForFences(d, 1, &fence, VK_TRUE, 2000000000ULL));
    CHECK(vkResetFences(d, 1, &fence));
#if QUEUE_PROBE
    CHECK(vkQueueWaitIdle(queue));
    CHECK(inspectFrame(j));
    if (j == 31) {
      queueResult = 0;
      goto done;
    }
#endif
  }
  CHECK(vkQueueWaitIdle(queue));
#if HDR_PROBE
  if (target.ramp) {
    logSpace(target.window, target.space, 480);
    logLastBuffer(target.window);
  }
#endif

#if AV_CLOCK
  struct timespec tail = {.tv_nsec = 200000000};
  CHECK(nanosleep(&tail, NULL));
  CHECK(readClock(&audio, 481));
  CHECK(releaseClock(&audio));
  LOG("audio_released");
#endif
  long long period = 0;
  CHECK(OH_NativeVSync_GetPeriod(vs, &period));
#if VK_SOAK
  LOG("presented=18000 period=%{public}lld", period);
#else
#if SCAN_IDS
  LOG("epoch_us=%{public}llu", (unsigned long long)start);
#endif
  for (int i = 0; i < 480; i += 12) {
    char buf[300] = {0};
    size_t used = 0;
    for (int j = 0; j < 12; j++) {
      int len = snprintf(buf + used, sizeof(buf) - used, " %llu",
                         (unsigned long long)times[i + j]);
      NEED(len > 0 && (size_t)len < sizeof(buf) - used);
      used += (size_t)len;
    }
    LOG("us[%{public}d]=%{public}s", i, buf);
  }
#if PACE_PROBE
  reportTiming();
#endif
  LOG("presented=480 period=%{public}lld", period);
#endif
  pthread_mutex_lock(&lock);
  while (!atomic_load(&stop))
    pthread_cond_wait(&finished, &lock);
  pthread_mutex_unlock(&lock);
done:
#if AV_CLOCK
  if (releaseClock(&audio)) LOG("audio_release_error");
#endif
#if PACE_PROBE
  retireTick();
#endif
  if (vs)
    OH_NativeVSync_Destroy(vs);
  if (initialized)
    sem_destroy(&tick);
  if (d) {
    vkDeviceWaitIdle(d);
    vkDestroyFence(d, fence, NULL);
    vkDestroyCommandPool(d, pool, NULL);
    vkDestroyPipeline(d, pipeline, NULL);
    vkDestroyPipelineLayout(d, layout, NULL);
    for (int i = 0; i < 2; i++)
      vkDestroyShaderModule(d, shaders[i], NULL);
    for (int i = 0; i < LIMIT; i++) {
      vkDestroyFramebuffer(d, fbs[i], NULL);
      vkDestroyImageView(d, views[i], NULL);
      vkDestroySemaphore(d, rendered[i], NULL);
    }
    vkDestroySemaphore(d, ready, NULL);
    vkDestroyRenderPass(d, pass, NULL);
    vkDestroySwapchainKHR(d, chain, NULL);
    vkDestroyDevice(d, NULL);
  }
  if (surface)
    vkDestroySurfaceKHR(inst, surface, NULL);
  if (inst)
    vkDestroyInstance(inst, NULL);
  LOG("released");
  return NULL;
}

#if QUEUE_PROBE
int presentQueue(OHNativeWindow *window, int hlg) {
  target.window = window;
  target.width = 1080;
  target.height = 2292;
  target.format = VK_FORMAT_A2B10G10R10_UNORM_PACK32;
  target.space = hlg < 0 ? VK_COLOR_SPACE_SRGB_NONLINEAR_KHR :
      (hlg ? VK_COLOR_SPACE_HDR10_HLG_EXT : VK_COLOR_SPACE_HDR10_ST2084_EXT);
  target.ramp = 1;
  queueResult = 1;
  render(NULL);
  return queueResult;
}
#else
static void destroy(OH_NativeXComponent *c, void *w) {
  (void)c;
  (void)w;
  if (running) {
    OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevLife", "hide");
    pthread_mutex_lock(&lock);
    atomic_store(&stop, true);
    pthread_cond_signal(&finished);
    pthread_mutex_unlock(&lock);
    pthread_join(thread, NULL);
    running = false;
  }
}
static void createSurface(OH_NativeXComponent *c, void *w) {
  destroy(c, w);
  OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevLife", "show");
  uint64_t width = 0, height = 0;
  if (OH_NativeXComponent_GetXComponentSize(c, w, &width, &height) != 0 ||
      !width || !height) {
    LOG("invalid size");
    return;
  }
  char id[OH_XCOMPONENT_ID_LEN_MAX + 1];
  memset(id, 0, sizeof(id));
  uint64_t length = sizeof(id);
  if (OH_NativeXComponent_GetXComponentId(c, id, &length) != 0)
    return;
#if PACE_PROBE
  pacing = !strcmp(id, "vkSurface64hlgNext") ? NEXT_TICK :
           !strcmp(id, "vkSurface64hlgAcquire") ? ACQUIRE_FIRST : NORMAL;
  target.requestedImages = !strcmp(id, "vkSurface64hlg3") ? 3 :
                           !strcmp(id, "vkSurface64hlg5") ? 5 : 0;
  if (pacing != NORMAL || target.requestedImages)
    id[sizeof("vkSurface64hlg") - 1] = 0;
#if GRAY_RAMP
  if (!strcmp(id, "vkSurface64early")) {
    pacing = ACQUIRE_FIRST;
    id[sizeof("vkSurface64") - 1] = 0;
  }
#endif
#endif
  const VkFormat allowed[] = {
      VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_R8G8B8A8_SRGB,
      VK_FORMAT_B8G8R8A8_UNORM, VK_FORMAT_B8G8R8A8_SRGB,
      VK_FORMAT_A2R10G10B10_UNORM_PACK32, VK_FORMAT_A2B10G10R10_UNORM_PACK32,
      VK_FORMAT_R16G16B16A16_SFLOAT, VK_FORMAT_R5G6B5_UNORM_PACK16};
  target.format = VK_FORMAT_UNDEFINED;
  for (size_t i = 0; i < sizeof(allowed) / sizeof(allowed[0]); ++i) {
    char expected[32];
    snprintf(expected, sizeof(expected), "vkSurface%u", (unsigned)allowed[i]);
    if (!strcmp(id, expected))
      target.format = allowed[i];
  }
  target.space = VK_COLOR_SPACE_SRGB_NONLINEAR_KHR;
#if HDR_PROBE
  target.ramp = !strcmp(id, "vkSurface64sdr") || !strcmp(id, "vkSurface64pq") ||
                !strcmp(id, "vkSurface64hlg");
  if (target.ramp) {
    target.format = VK_FORMAT_A2B10G10R10_UNORM_PACK32;
    if (!strcmp(id, "vkSurface64pq"))
      target.space = VK_COLOR_SPACE_HDR10_ST2084_EXT;
    if (!strcmp(id, "vkSurface64hlg"))
      target.space = VK_COLOR_SPACE_HDR10_HLG_EXT;
  }
#endif
  if (!target.format) {
    LOG("invalid format id");
    return;
  }
  target.window = w;
  target.width = width;
  target.height = height;
  atomic_store(&stop, false);
  running = pthread_create(&thread, NULL, render, NULL) == 0;
}
static void showSurface(OH_NativeXComponent *c, void *w) {
  if (!running)
    createSurface(c, w);
}
static napi_value init(napi_env env, napi_value exports) {
  napi_value obj;
  void *ptr = NULL;
  static OH_NativeXComponent_Callback cb = {.OnSurfaceCreated = createSurface,
                                            .OnSurfaceDestroyed = destroy};
  if (napi_get_named_property(env, exports, OH_NATIVE_XCOMPONENT_OBJ, &obj) !=
          napi_ok ||
      napi_unwrap(env, obj, &ptr) != napi_ok || !ptr ||
      OH_NativeXComponent_RegisterCallback(ptr, &cb) != 0 ||
      OH_NativeXComponent_RegisterSurfaceHideCallback(ptr, destroy) != 0 ||
      OH_NativeXComponent_RegisterSurfaceShowCallback(ptr, showSurface) != 0)
    LOG("registration failed");
  return exports;
}
static napi_module module = {
    .nm_version = 1, .nm_register_func = init, .nm_modname = "present"};
__attribute__((constructor)) static void registerModule(void) {
  napi_module_register(&module);
}
#endif
