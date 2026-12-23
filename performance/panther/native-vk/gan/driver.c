#include <vulkan/vulkan.h>

extern int startSkia(VkInstance,VkPhysicalDevice,VkDevice,VkQueue,uint32_t,
                     PFN_vkGetInstanceProcAddr,PFN_vkGetDeviceProcAddr);

int startDriver(void)
{
    const VkApplicationInfo application = {
        .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "Panther RSUniRender",
        .apiVersion = VK_API_VERSION_1_1
    };
    const VkInstanceCreateInfo info = {
        .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &application
    };
    VkInstance instance;
    if (vkCreateInstance(&info, NULL, &instance) != VK_SUCCESS) return 1;
    int result = 2;
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    if (vkEnumeratePhysicalDevices(instance, &count, &gpu) != VK_SUCCESS || count != 1) goto out;
    VkPhysicalDeviceProperties prop;
    vkGetPhysicalDeviceProperties(gpu,&prop);
    if (prop.vendorID != 0x13b5 || prop.deviceType != VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU) goto out;
    VkQueueFamilyProperties qf[32];
    count = 32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,qf);
    const VkQueueFlags flags = VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT;
    uint32_t q = 0;
    while (q < count && (qf[q].queueFlags & flags) != flags) ++q;
    if (q == count) goto out;
    float priority = 1;
    const VkDeviceQueueCreateInfo qi = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = q, .queueCount = 1, .pQueuePriorities = &priority
    };
    const char *extensions[] = {"VK_KHR_external_memory_fd", "VK_EXT_external_memory_dma_buf",
                                "VK_EXT_image_drm_format_modifier","VK_KHR_external_fence_fd"};
    const VkDeviceCreateInfo di = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi,
        .enabledExtensionCount = 4, .ppEnabledExtensionNames = extensions
    };
    VkDevice device;
    result = 3;
    if (vkCreateDevice(gpu,&di,NULL,&device) != VK_SUCCESS) goto out;
    VkQueue queue;
    vkGetDeviceQueue(device,q,0,&queue);
    result = startSkia(instance,gpu,device,queue,q,vkGetInstanceProcAddr,vkGetDeviceProcAddr);
    if (!result) return 0;
    vkDestroyDevice(device,NULL);
out:
    vkDestroyInstance(instance,NULL);
    return result;
}
