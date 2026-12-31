#include <stdio.h>
#include <vulkan/vulkan.h>
#define CHECK(expr) do{int rc=(expr);if(rc!=VK_SUCCESS){printf("%s %d\n",#expr,rc);return 1;}}while(0)
#ifdef WSI
#include "present.h"
#endif
int main(void){
 setbuf(stdout,NULL);
 uint32_t n=0;
 CHECK(vkEnumerateInstanceExtensionProperties(NULL,&n,NULL));printf("extensions %u\n",n);
 VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.apiVersion=VK_API_VERSION_1_1};
 VkInstanceCreateInfo info={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&app};
 VkExtensionProperties ext[128];n=128;CHECK(vkEnumerateInstanceExtensionProperties(NULL,&n,ext));for(int x=0;x<n;x++)puts(ext[x].extensionName);
#ifdef DIRECT
 extern PFN_vkVoidFunction vk_icdGetInstanceProcAddr(VkInstance,const char*);
 VkDirectDriverLoadingInfoLUNARG driver={.sType=VK_STRUCTURE_TYPE_DIRECT_DRIVER_LOADING_INFO_LUNARG,.pfnGetInstanceProcAddr=vk_icdGetInstanceProcAddr};
 VkDirectDriverLoadingListLUNARG list={.sType=VK_STRUCTURE_TYPE_DIRECT_DRIVER_LOADING_LIST_LUNARG,.mode=VK_DIRECT_DRIVER_LOADING_MODE_EXCLUSIVE_LUNARG,.driverCount=1,.pDrivers=&driver};
 const char* name="VK_LUNARG_direct_driver_loading";
 info.enabledExtensionCount=1;info.ppEnabledExtensionNames=&name;info.pNext=&list;
#endif
#ifdef WSI
 const char* extensions[]={"VK_KHR_surface","VK_OHOS_surface","VK_LUNARG_direct_driver_loading"};
 info.ppEnabledExtensionNames=extensions;info.enabledExtensionCount=2+(info.pNext!=NULL);
#endif
 VkInstance i;CHECK(vkCreateInstance(&info,NULL,&i));
 VkPhysicalDevice p;n=1;CHECK(vkEnumeratePhysicalDevices(i,&n,&p));if(!n)return 2;
 VkPhysicalDeviceProperties prop;vkGetPhysicalDeviceProperties(p,&prop);
 printf("%s vendor=%x api=%u.%u.%u\n",prop.deviceName,prop.vendorID,VK_VERSION_MAJOR(prop.apiVersion),VK_VERSION_MINOR(prop.apiVersion),VK_VERSION_PATCH(prop.apiVersion));
 float priority=1.0;
 VkDeviceQueueCreateInfo q={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueCount=1,.pQueuePriorities=&priority};
 VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&q};
#ifdef WSI
 const char* swap="VK_KHR_swapchain";di.ppEnabledExtensionNames=&swap;di.enabledExtensionCount=1;
#endif
 VkDevice d;CHECK(vkCreateDevice(p,&di,NULL,&d));
 VkQueue queue;vkGetDeviceQueue(d,0,0,&queue);
#ifdef WSI
 if(present(i,p,d,queue))return 5;
#endif
 CHECK(vkQueueWaitIdle(queue));vkDestroyDevice(d,NULL);vkDestroyInstance(i,NULL);puts("device queue pass");return 0;
}
