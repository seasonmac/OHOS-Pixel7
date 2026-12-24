#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan.h>
#define OK(x)                                                                  \
  do {                                                                         \
    VkResult rc = (x);                                                         \
    if (rc != VK_SUCCESS) {                                                    \
      fprintf(stderr, "%s failed %d\n", #x, rc);                               \
      return 1;                                                                \
    }                                                                          \
  } while (0)

int main(void) {
  alarm(25);
  setbuf(stdout, NULL);
  VkInstance instance;
  VkInstanceCreateInfo info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
  OK(vkCreateInstance(&info, NULL, &instance));
  VkPhysicalDevice gpu;
  uint32_t count = 1;
  OK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
  if (!count)
    return 2;
  VkPhysicalDeviceProperties prop;
  vkGetPhysicalDeviceProperties(gpu, &prop);
  printf("Vulkan %s %u.%u\n", prop.deviceName,
         VK_VERSION_MAJOR(prop.apiVersion), VK_VERSION_MINOR(prop.apiVersion));
  if (!strstr(prop.deviceName, "Mali"))
    return 3;
  VkQueueFamilyProperties qf[32];
  count = 32;
  vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, qf);
  uint32_t q = 0;
  while (q < count &&
         (qf[q].queueFlags & (VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT)) !=
             (VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT))
    q++;
  if (q == count)
    return 4;
  float priority = 1;
  VkDeviceQueueCreateInfo qi = {.sType =
                                    VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
                                .queueFamilyIndex = q,
                                .queueCount = 1,
                                .pQueuePriorities = &priority};
  VkDeviceCreateInfo di = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                           .queueCreateInfoCount = 1,
                           .pQueueCreateInfos = &qi};
  VkDevice d;
  OK(vkCreateDevice(gpu, &di, NULL, &d));
  VkQueue queue;
  vkGetDeviceQueue(d, q, 0, &queue);
  const size_t bytes = 1080 * 2400 * 4;
  VkBufferCreateInfo bi = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
                           .size = bytes,
                           .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                                    VK_BUFFER_USAGE_TRANSFER_DST_BIT};
  VkBuffer b;
  OK(vkCreateBuffer(d, &bi, NULL, &b));
  VkMemoryRequirements req;
  vkGetBufferMemoryRequirements(d, b, &req);
  VkPhysicalDeviceMemoryProperties mp;
  vkGetPhysicalDeviceMemoryProperties(gpu, &mp);
  uint32_t t = 0, flags = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                          VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
  while (t < mp.memoryTypeCount &&
         (!(req.memoryTypeBits & (1u << t)) ||
          (mp.memoryTypes[t].propertyFlags & flags) != flags))
    t++;
  if (t == mp.memoryTypeCount)
    return 6;
  VkMemoryAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                             .allocationSize = req.size,
                             .memoryTypeIndex = t};
  VkDeviceMemory memory;
  OK(vkAllocateMemory(d, &ai, NULL, &memory));
  OK(vkBindBufferMemory(d, b, memory, 0));
  void *data;
  OK(vkMapMemory(d, memory, 0, bytes, 0, &data));
  static const uint32_t code[] =
#include "../../performance/panther/gpu/mali_comp.h"
      ;
  VkShaderModuleCreateInfo si = {
      .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
      .codeSize = sizeof code,
      .pCode = code};
  VkShaderModule shader;
  OK(vkCreateShaderModule(d, &si, NULL, &shader));
  VkDescriptorSetLayoutBinding binding = {0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                          1, VK_SHADER_STAGE_COMPUTE_BIT, NULL};
  VkDescriptorSetLayoutCreateInfo li = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 1,
      .pBindings = &binding};
  VkDescriptorSetLayout layout;
  OK(vkCreateDescriptorSetLayout(d, &li, NULL, &layout));
  VkPushConstantRange range = {VK_SHADER_STAGE_COMPUTE_BIT, 0, 4};
  VkPipelineLayoutCreateInfo pli = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &layout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &range};
  VkPipelineLayout pl;
  OK(vkCreatePipelineLayout(d, &pli, NULL, &pl));
  VkComputePipelineCreateInfo ci = {
      .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
      .layout = pl,
      .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                .stage = VK_SHADER_STAGE_COMPUTE_BIT,
                .module = shader,
                .pName = "main"}};
  VkPipeline pipe;
  OK(vkCreateComputePipelines(d, VK_NULL_HANDLE, 1, &ci, NULL, &pipe));
  VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
  VkDescriptorPoolCreateInfo pi = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 1,
      .poolSizeCount = 1,
      .pPoolSizes = &ps};
  VkDescriptorPool pool;
  OK(vkCreateDescriptorPool(d, &pi, NULL, &pool));
  VkDescriptorSetAllocateInfo sai = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
      .descriptorPool = pool,
      .descriptorSetCount = 1,
      .pSetLayouts = &layout};
  VkDescriptorSet set;
  OK(vkAllocateDescriptorSets(d, &sai, &set));
  VkDescriptorBufferInfo db = {b, 0, bytes};
  VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                                .dstSet = set,
                                .descriptorCount = 1,
                                .descriptorType =
                                    VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                .pBufferInfo = &db};
  vkUpdateDescriptorSets(d, 1, &write, 0, NULL);
  VkCommandPoolCreateInfo cpi = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
      .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT,
      .queueFamilyIndex = q};
  VkCommandPool cp;
  OK(vkCreateCommandPool(d, &cpi, NULL, &cp));
  VkCommandBufferAllocateInfo cbi = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
      .commandPool = cp,
      .commandBufferCount = 1};
  VkCommandBuffer cb;
  OK(vkAllocateCommandBuffers(d, &cbi, &cb));
  VkCommandBufferBeginInfo begin = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
  VkMemoryBarrier barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                             .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT,
                             .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
  VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                         .commandBufferCount = 1,
                         .pCommandBuffers = &cb};

  for (uint32_t f = 0; f < 8; f++) {
    OK(vkBeginCommandBuffer(cb, &begin));
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &set,
                            0, NULL);
    vkCmdPushConstants(cb, pl, VK_SHADER_STAGE_COMPUTE_BIT, 0, 4, &f);

    vkCmdDispatch(cb, 135, 300, 1);
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                         VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier, 0, NULL, 0,
                         NULL);
    OK(vkEndCommandBuffer(cb));
    OK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
    OK(vkQueueWaitIdle(queue));
    const uint32_t *pixels = data;

    for (uint32_t i = 0; i < 1080u * 2400u; i++) {
      uint32_t x = i % 1080, y = i / 1080;
      uint32_t expected = 0xff000000u | ((x + f) & 255) |
                          (((y + f) & 255) << 8) | (((x ^ y ^ f) & 255) << 16);
      if (pixels[i] != expected) {
        fprintf(stderr, "frame %u [%u,%u] %08x expected %08x\n", f, x, y,
                pixels[i], expected);
        return 7;
      }
    }
  }
  vkDestroyCommandPool(d, cp, NULL);
  vkDestroyDescriptorPool(d, pool, NULL);
  vkDestroyPipeline(d, pipe, NULL);
  vkDestroyPipelineLayout(d, pl, NULL);
  vkDestroyDescriptorSetLayout(d, layout, NULL);
  vkDestroyShaderModule(d, shader, NULL);
  vkUnmapMemory(d, memory);
  vkDestroyBuffer(d, b, NULL);
  vkFreeMemory(d, memory, NULL);
  vkDestroyDevice(d, NULL);
  vkDestroyInstance(instance, NULL);
  puts("Vulkan compute verified 8 x 1080 x 2400 RGBA8");
  return 0;
}
