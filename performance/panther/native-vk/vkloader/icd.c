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
#include <pthread.h>
static struct device *dev;
static pthread_once_t once=PTHREAD_ONCE_INIT;
static void open_hal(void){
 if(access("/dev/mali0",R_OK|W_OK))return;
 void *lib=dlopen("libpanther_mali.so",RTLD_NOW|RTLD_LOCAL);
 if(!lib){fprintf(stderr,"Mali unavailable %s\n",dlerror());return;}
 struct module *m=dlsym(lib,"HMI");
 if(!m||!m->methods||m->methods->open(m,"vk0",&dev)) dev=NULL;
}
VKAPI_ATTR VkResult VKAPI_CALL vk_icdNegotiateLoaderICDInterfaceVersion(uint32_t *version){
 if(!version||!*version)return VK_ERROR_INCOMPATIBLE_DRIVER;
 if(*version>7)*version=7;
 return VK_SUCCESS;
}
#include "native.h"
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vk_icdGetInstanceProcAddr(VkInstance instance,const char* name){
 pthread_once(&once,open_hal);
 if(!dev||!name)return NULL;
 if(!strcmp(name,"vk_icdNegotiateLoaderICDInterfaceVersion"))return (PFN_vkVoidFunction)vk_icdNegotiateLoaderICDInterfaceVersion;
 if(!strcmp(name,"vk_icdGetInstanceProcAddr"))return (PFN_vkVoidFunction)vk_icdGetInstanceProcAddr;
 if(!strcmp(name,"vkCreateInstance"))return (PFN_vkVoidFunction)createInstance;
 if(!strcmp(name,"vkEnumerateInstanceExtensionProperties"))return (PFN_vkVoidFunction)dev->enumerate;
 if(instance){MAP(GetDeviceProcAddr,gdpa);MAP(CreateDevice,createDevice);MAP(EnumerateDeviceExtensionProperties,enumerate);PFN_vkVoidFunction p=special(name);if(p)return p;}
 return dev->get(instance,name);
}
