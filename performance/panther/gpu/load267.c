#include <dlfcn.h>
#include <fcntl.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <vulkan/vulkan.h>
// Android LP64 hardware module and hwvulkan_device_t prefix.
struct module;
struct device {
  uint32_t tag, version;
  struct module *module;
  uint64_t reserved[12];
  int (*close)(struct device *);
  PFN_vkEnumerateInstanceExtensionProperties enumerate;
  PFN_vkCreateInstance create;
  PFN_vkGetInstanceProcAddr get;
};
struct methods {
  int (*open)(struct module *, const char *, struct device **);
};
struct module {
  uint32_t tag;
  uint16_t major, minor;
  const char *id, *name, *author;
  struct methods *methods;
};
#define OK(expr)                                                               \
  do {                                                                         \
    int r = (expr);                                                            \
    if (r) {                                                                   \
      printf("%s failed %d\n", #expr, r);                                      \
      return 1;                                                                \
    }                                                                          \
  } while (0)
#define GET(x)                                                                 \
  PFN_vk##x x = (PFN_vk##x)dev->get(instance, "vk" #x);                        \
  if (!x)                                                                      \
  return 2
#include "load267.h"
int main(void) {
  setbuf(stdout, NULL);
  void *lib = dlopen("libGLES_mali.so", RTLD_NOW);
  if (!lib) {
    puts(dlerror());
    return 1;
  }
  struct module *m = dlsym(lib, "HMI");
  if (!m)
    return 1;
  printf("%s %s\n", m->id, m->name);
  struct device *dev = NULL;
  OK(m->methods->open(m, "vk0", &dev));
  puts("opened");
  VkInstance instance;
  VkApplicationInfo application = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                                   .apiVersion = VK_API_VERSION_1_1};
  VkInstanceCreateInfo info = {.pApplicationInfo = &application,
                               .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
  OK(dev->create(&info, NULL, &instance));
  puts("instance");
  GET(EnumeratePhysicalDevices);
  GET(GetPhysicalDeviceProperties);
  uint32_t count = 1;
  VkPhysicalDevice gpu;
  OK(EnumeratePhysicalDevices(instance, &count, &gpu));
  if (!count)
    return 3;
  VkPhysicalDeviceProperties prop;
  GetPhysicalDeviceProperties(gpu, &prop);
  puts(prop.deviceName);
  GET(EnumerateDeviceExtensionProperties);
  VkExtensionProperties exts[512];
  count = 512;
  OK(EnumerateDeviceExtensionProperties(gpu, NULL, &count, exts));
  for (uint32_t i = 0; i < count; ++i) {
    const char *name = exts[i].extensionName;
    if (strstr(name, "external_memory") || strstr(name, "hardware_buffer") ||
        strstr(name, "external_semaphore") || strstr(name, "native_buffer"))
      puts(name);
  }
  GET(GetPhysicalDeviceQueueFamilyProperties);
  GET(GetPhysicalDeviceMemoryProperties);
  GET(CreateDevice);
  GET(GetDeviceProcAddr);
  VkQueueFamilyProperties qf[32];
  count = 32;
  GetPhysicalDeviceQueueFamilyProperties(gpu, &count, qf);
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
  const char *extensions[] = {"VK_KHR_external_memory_fd",
                              "VK_EXT_external_memory_dma_buf"};
  VkDeviceCreateInfo di = {.enabledExtensionCount = 2,
                           .ppEnabledExtensionNames = extensions,
                           .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                           .queueCreateInfoCount = 1,
                           .pQueueCreateInfos = &qi};
  VkDevice d;
  OK(CreateDevice(gpu, &di, NULL, &d));
  puts("device");
#define D(x)                                                                   \
  PFN_vk##x x = (PFN_vk##x)GetDeviceProcAddr(d, "vk" #x);                      \
  if (!x) {                                                                    \
    puts(#x);                                                                  \
    return 5;                                                                  \
  }
  D(GetDeviceQueue);
  D(CreateBuffer);
  D(GetBufferMemoryRequirements);
  D(AllocateMemory);
  D(BindBufferMemory) D(MapMemory);
  D(CreateShaderModule);
  D(CreateDescriptorSetLayout);
  D(CreatePipelineLayout);
  D(CreateComputePipelines) D(CreateDescriptorPool);
  D(AllocateDescriptorSets);
  D(UpdateDescriptorSets);
  D(CreateCommandPool);
  D(AllocateCommandBuffers);
  D(BeginCommandBuffer);
  D(CmdBindPipeline);
  D(CmdBindDescriptorSets);
  D(CmdPushConstants);
  D(CmdDispatch);
  D(CmdPipelineBarrier);
  D(EndCommandBuffer);
  D(QueueSubmit);
  D(QueueWaitIdle);
  D(UnmapMemory);
  D(DestroyBuffer);
  D(FreeMemory);
  D(DestroyPipeline);
  D(DestroyPipelineLayout);
  D(DestroyDescriptorSetLayout);
  D(DestroyDescriptorPool);
  D(DestroyCommandPool);
  D(DestroyShaderModule);
  D(DestroyDevice);
  GET(DestroyInstance);
  VkQueue queue;
  GetDeviceQueue(d, q, 0, &queue);
  const size_t bytes = 1080 * 2400 * 4;
  VkBufferCreateInfo bi = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
                           .size = bytes,
                           .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                                    VK_BUFFER_USAGE_TRANSFER_DST_BIT};
  VkBuffer b;
  OK(CreateBuffer(d, &bi, NULL, &b));
  VkMemoryRequirements req;
  GetBufferMemoryRequirements(d, b, &req);
  VkPhysicalDeviceMemoryProperties mp;
  GetPhysicalDeviceMemoryProperties(gpu, &mp);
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
  OK(AllocateMemory(d, &ai, NULL, &memory));
  OK(BindBufferMemory(d, b, memory, 0));
  void *data;
  OK(MapMemory(d, memory, 0, bytes, 0, &data));
  static const uint32_t code[] =
#include "mali_comp.h"
      ;
  VkShaderModuleCreateInfo si = {
      .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
      .codeSize = sizeof code,
      .pCode = code};
  VkShaderModule shader;
  OK(CreateShaderModule(d, &si, NULL, &shader));
  VkDescriptorSetLayoutBinding binding = {0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                          1, VK_SHADER_STAGE_COMPUTE_BIT, NULL};
  VkDescriptorSetLayoutCreateInfo li = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 1,
      .pBindings = &binding};
  VkDescriptorSetLayout layout;
  OK(CreateDescriptorSetLayout(d, &li, NULL, &layout));
  VkPushConstantRange range = {VK_SHADER_STAGE_COMPUTE_BIT, 0, 4};
  VkPipelineLayoutCreateInfo pli = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &layout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &range};
  VkPipelineLayout pl;
  OK(CreatePipelineLayout(d, &pli, NULL, &pl));
  VkComputePipelineCreateInfo ci = {
      .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
      .layout = pl,
      .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                .stage = VK_SHADER_STAGE_COMPUTE_BIT,
                .module = shader,
                .pName = "main"}};
  VkPipeline pipe;
  OK(CreateComputePipelines(d, VK_NULL_HANDLE, 1, &ci, NULL, &pipe));
  VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
  VkDescriptorPoolCreateInfo pi = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 1,
      .poolSizeCount = 1,
      .pPoolSizes = &ps};
  VkDescriptorPool pool;
  OK(CreateDescriptorPool(d, &pi, NULL, &pool));
  VkDescriptorSetAllocateInfo sai = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
      .descriptorPool = pool,
      .descriptorSetCount = 1,
      .pSetLayouts = &layout};
  VkDescriptorSet set;
  OK(AllocateDescriptorSets(d, &sai, &set));
  VkDescriptorBufferInfo db = {b, 0, bytes};
  VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                                .dstSet = set,
                                .descriptorCount = 1,
                                .descriptorType =
                                    VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                .pBufferInfo = &db};
  UpdateDescriptorSets(d, 1, &write, 0, NULL);
  VkCommandPoolCreateInfo cpi = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
      .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT,
      .queueFamilyIndex = q};
  VkCommandPool cp;
  OK(CreateCommandPool(d, &cpi, NULL, &cp));
  VkCommandBufferAllocateInfo cbi = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
      .commandPool = cp,
      .commandBufferCount = 1};
  VkCommandBuffer cb;
  OK(AllocateCommandBuffers(d, &cbi, &cb));
  VkCommandBufferBeginInfo begin = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
  VkMemoryBarrier barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                             .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT,
                             .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
  VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                         .commandBufferCount = 1,
                         .pCommandBuffers = &cb};

  for(int phase=0;phase<3;phase++){
    if(!thermal())return 9;
    long start=micros(),next=start;
    uint32_t f=0;
    do {
      if(micros()>=next){if(!thermal())return 9;next=micros()+40000;}
    OK(BeginCommandBuffer(cb, &begin));
    CmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    CmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &set, 0,
                          NULL);
    CmdPushConstants(cb, pl, VK_SHADER_STAGE_COMPUTE_BIT, 0, 4, &f);

    VkMemoryBarrier waw={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
      .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,.dstAccessMask=VK_ACCESS_SHADER_WRITE_BIT};
    for(int repeat=0;repeat<(phase==1?12:1);repeat++){
      if(repeat)CmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
        VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&waw,0,NULL,0,NULL);
      CmdDispatch(cb,135,300,1);
    }
    CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                       VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier, 0, NULL, 0,
                       NULL);
    OK(EndCommandBuffer(cb));
    OK(QueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
    OK(QueueWaitIdle(queue));
    const uint32_t *pixels = data;

      const uint32_t idx=(f*65537u)%2592000u;
      if(pixels[idx]!=expected267(idx,f))return 7;
      ++f;
      if(phase!=1)usleep(50000);
    }while(micros()-start<500000);
    long end=micros();
    for(uint32_t i=0;i<2592000;i+=997)
        if(((const uint32_t *)data)[i]!=expected267(i,f-1))return 7;
    printf("PHASE %d %ld %ld %u verified\n",phase,start,end,f);
  }
  DestroyCommandPool(d, cp, NULL);
  DestroyDescriptorPool(d, pool, NULL);
  DestroyPipeline(d, pipe, NULL);
  DestroyPipelineLayout(d, pl, NULL);
  DestroyDescriptorSetLayout(d, layout, NULL);
  DestroyShaderModule(d, shader, NULL);
  UnmapMemory(d, memory);
  DestroyBuffer(d, b, NULL);
  FreeMemory(d, memory, NULL);
  DestroyDevice(d, NULL);
  DestroyInstance(instance, NULL);
  dev->close(dev);
  return 0;
}
