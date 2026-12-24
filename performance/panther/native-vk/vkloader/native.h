#include <vulkan/vulkan_ohos.h>
#include <native_window/buffer_handle.h>
#include <stdatomic.h>
#include <errno.h>
#include <poll.h>
#define FUNCTIONS(X) X(EnumerateDeviceExtensionProperties) X(CreateDevice) X(GetDeviceProcAddr) X(QueueSubmit) X(QueueWaitIdle)
#define DECL(n) static _Atomic(PFN_vk##n) real##n;
FUNCTIONS(DECL)
#undef DECL
static VkResult createInstance(const VkInstanceCreateInfo* ci,const VkAllocationCallbacks* cb,VkInstance* out){
 VkResult rc=dev->create(ci,cb,out);
 if(rc==VK_SUCCESS){
 #define LOAD(n) real##n=(PFN_vk##n)dev->get(*out,"vk"#n);
 FUNCTIONS(LOAD)
 #undef LOAD
 }
 return rc;
}
static VkResult enumerate(VkPhysicalDevice gpu,const char* layer,uint32_t* count,VkExtensionProperties* props){
 if(layer)return realEnumerateDeviceExtensionProperties(gpu,layer,count,props);
 uint32_t cap=props?*count:0;
 VkResult rc=realEnumerateDeviceExtensionProperties(gpu,NULL,count,props);
 if(rc!=VK_SUCCESS)return rc;
 if(props){
  if(cap<=*count)return VK_INCOMPLETE;
  props[*count]=(VkExtensionProperties){VK_OHOS_NATIVE_BUFFER_EXTENSION_NAME,1};
 }
 ++*count;
 return VK_SUCCESS;
}
static VkResult createDevice(VkPhysicalDevice gpu,const VkDeviceCreateInfo* info,const VkAllocationCallbacks* cb,VkDevice* out){
 const char* add[]={"VK_KHR_external_memory_fd","VK_EXT_external_memory_dma_buf","VK_EXT_image_drm_format_modifier","VK_KHR_external_semaphore_fd","VK_KHR_external_fence_fd"};
 VkDeviceCreateInfo ci=*info;
 const char** ext=calloc(5+(size_t)ci.enabledExtensionCount,sizeof(*ext));
 if(!ext)return VK_ERROR_OUT_OF_HOST_MEMORY;
 unsigned n=0;
 for(unsigned i=0;i<ci.enabledExtensionCount;i++){
  const char* e=ci.ppEnabledExtensionNames[i];
  if(!strcmp(e,VK_OHOS_NATIVE_BUFFER_EXTENSION_NAME))continue;
  ext[n++]=e;
 }
 for(unsigned i=0;i<5;i++){
  unsigned j=0;while(j<n&&strcmp(ext[j],add[i]))j++;
  if(j==n)ext[n++]=add[i];
 }
 ci.ppEnabledExtensionNames=ext;ci.enabledExtensionCount=n;
 VkResult rc=realCreateDevice(gpu,&ci,cb,out);free(ext);return rc;
}
#define PROC(d,n) ((PFN_vk##n)realGetDeviceProcAddr(d,"vk"#n))
#ifdef PANTHER_EXTENDED_LINEAR
#include <native_buffer/buffer_common.h>
static int linearBytes(VkFormat fmt, const BufferHandle *handle) {
 switch (fmt) {
 case VK_FORMAT_R5G6B5_UNORM_PACK16:
  return !handle || handle->format == NATIVEBUFFER_PIXEL_FMT_RGB_565 ? 2 : 0;
 case VK_FORMAT_A2B10G10R10_UNORM_PACK32:
  return !handle || handle->format == NATIVEBUFFER_PIXEL_FMT_RGBA_1010102 ? 4 : 0;
 case VK_FORMAT_R8G8B8A8_UNORM: case VK_FORMAT_R8G8B8A8_SRGB:
 case VK_FORMAT_B8G8R8A8_UNORM: case VK_FORMAT_B8G8R8A8_SRGB:
  return 4;
 default:
  return 0;
 }
}
#endif
static VkResult usage(VkDevice d,VkFormat fmt,VkImageUsageFlags flags,uint64_t* u){
#ifdef PANTHER_EXTENDED_LINEAR
 if(!linearBytes(fmt,NULL))return VK_ERROR_FORMAT_NOT_SUPPORTED;
#else
 if(fmt!=VK_FORMAT_R8G8B8A8_UNORM&&fmt!=VK_FORMAT_R8G8B8A8_SRGB&&fmt!=VK_FORMAT_B8G8R8A8_UNORM&&fmt!=VK_FORMAT_B8G8R8A8_SRGB)return VK_ERROR_FORMAT_NOT_SUPPORTED;
#endif
 *u=0x308;return VK_SUCCESS;
}
static VkResult acquire(VkDevice d,VkImage img,int32_t fd,VkSemaphore sem,VkFence fence){
 VkResult rc=VK_SUCCESS;
 if(sem){
  int sfd=(fence&&fd>=0)?dup(fd):fd;
  if(sfd<0&&fd>=0){close(fd);return VK_ERROR_OUT_OF_HOST_MEMORY;}
  VkImportSemaphoreFdInfoKHR si={.sType=VK_STRUCTURE_TYPE_IMPORT_SEMAPHORE_FD_INFO_KHR,.semaphore=sem,
    .flags=VK_SEMAPHORE_IMPORT_TEMPORARY_BIT,.handleType=VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT,.fd=sfd};
  rc=PROC(d,ImportSemaphoreFdKHR)(d,&si);
  if(rc!=VK_SUCCESS&&sfd!=fd&&sfd>=0)close(sfd);
  if(rc==VK_SUCCESS&&!fence)return rc;
 }
 if(rc==VK_SUCCESS&&fence){
  VkImportFenceFdInfoKHR fi={.sType=VK_STRUCTURE_TYPE_IMPORT_FENCE_FD_INFO_KHR,.fence=fence,
    .flags=VK_FENCE_IMPORT_TEMPORARY_BIT,.handleType=VK_EXTERNAL_FENCE_HANDLE_TYPE_SYNC_FD_BIT,.fd=fd};
  rc=PROC(d,ImportFenceFdKHR)(d,&fi);
  if(rc==VK_SUCCESS)return rc;
 }
 if(fd>=0)close(fd);
 return rc;
}
typedef struct Memory {
 VkDevice device;
 VkImage image;
 VkDeviceMemory memory;
 VkFence releaseFence;
 struct Memory* next;
} Memory;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static Memory* imports;

// Present owns this image until the consumer receives its sync_file. A successful
// SYNC_FD export transfers the payload and resets the fence for its next use.
static VkResult release(VkQueue queue,uint32_t n,const VkSemaphore* waits,VkImage img,int32_t* fd){
 *fd=-1;
 VkPipelineStageFlags local[8];
 VkPipelineStageFlags *stages=n<=8 ? local : calloc(n,sizeof(*stages));
 if(!stages)return VK_ERROR_OUT_OF_HOST_MEMORY;
 for(uint32_t i=0;i<n;i++)stages[i]=VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
 VkSubmitInfo sub={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.waitSemaphoreCount=n,.pWaitSemaphores=waits,.pWaitDstStageMask=stages};
 pthread_mutex_lock(&lock);
 Memory* m=imports;
 while(m && m->image!=img)m=m->next;
 VkFence fence=m ? m->releaseFence : VK_NULL_HANDLE;
 VkDevice d=m ? m->device : VK_NULL_HANDLE;
 pthread_mutex_unlock(&lock);
 VkResult rc=realQueueSubmit(queue,1,&sub,fence);
 if(stages!=local)free(stages);
 if(rc!=VK_SUCCESS)return rc;
 if(!fence)return realQueueWaitIdle(queue);
 VkFenceGetFdInfoKHR fi={.sType=VK_STRUCTURE_TYPE_FENCE_GET_FD_INFO_KHR,.fence=fence,
     .handleType=VK_EXTERNAL_FENCE_HANDLE_TYPE_SYNC_FD_BIT};
 rc=PROC(d,GetFenceFdKHR)(d,&fi,fd);
#ifdef DIRECT
 printf("release rc=%d fd=%d waits=%u\n",rc,*fd,n);
#endif
 if(rc==VK_SUCCESS)return rc;
 *fd=-1;
 if(rc==VK_ERROR_DEVICE_LOST)return rc;
 rc=PROC(d,WaitForFences)(d,1,&fence,VK_TRUE,UINT64_MAX);
 if(rc!=VK_SUCCESS)return rc;
 return PROC(d,ResetFences)(d,1,&fence);
}
static VkResult image(VkDevice d,const VkImageCreateInfo *ci,const VkAllocationCallbacks* cb,VkImage *out){
 const VkNativeBufferOHOS* nb=ci->pNext;
 if(!nb||nb->sType!=VK_STRUCTURE_TYPE_NATIVE_BUFFER_OHOS)return PROC(d,CreateImage)(d,ci,cb,out);
 const BufferHandle* b=(const BufferHandle*)nb->handle;
#ifdef PANTHER_EXTENDED_LINEAR
 int64_t bytes=linearBytes(ci->format,b);
 if(!bytes || (b && b->stride % 64))return VK_ERROR_INVALID_EXTERNAL_HANDLE;
#else
 const int64_t bytes=4;
#endif
 if(!b||b->fd<0||b->width<=0||b->height<=0||b->stride<bytes*b->width||b->size<(int64_t)b->stride*b->height||
    (b->usage&(1ULL<<11))||ci->flags&VK_IMAGE_CREATE_PROTECTED_BIT||ci->extent.width!=b->width||ci->extent.height!=b->height)
    return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 VkSubresourceLayout plane={.rowPitch=b->stride};
 VkImageDrmFormatModifierExplicitCreateInfoEXT mod={.sType=VK_STRUCTURE_TYPE_IMAGE_DRM_FORMAT_MODIFIER_EXPLICIT_CREATE_INFO_EXT,.drmFormatModifierPlaneCount=1,.pPlaneLayouts=&plane};
 VkExternalMemoryImageCreateInfo ext={.sType=VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO,.pNext=&mod,.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT};
 VkImageCreateInfo c=*ci;c.pNext=&ext;c.tiling=VK_IMAGE_TILING_DRM_FORMAT_MODIFIER_EXT;
 Memory* m=calloc(1,sizeof(*m));if(!m)return VK_ERROR_OUT_OF_HOST_MEMORY;
 m->device=d;
 VkResult rc=PROC(d,CreateImage)(d,&c,cb,&m->image);if(rc!=VK_SUCCESS){free(m);return rc;}
 VkMemoryRequirements req;PROC(d,GetImageMemoryRequirements)(d,m->image,&req);
 VkMemoryFdPropertiesKHR fp={.sType=VK_STRUCTURE_TYPE_MEMORY_FD_PROPERTIES_KHR};
 rc=PROC(d,GetMemoryFdPropertiesKHR)(d,VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT,b->fd,&fp);
 if(rc!=VK_SUCCESS)goto fail;
 if(req.size>b->size||!(req.memoryTypeBits&fp.memoryTypeBits)){rc=VK_ERROR_INVALID_EXTERNAL_HANDLE;goto fail;}
 VkMemoryDedicatedAllocateInfo dedicated={.sType=VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,.image=m->image};
 VkImportMemoryFdInfoKHR imp={.sType=VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR,.pNext=&dedicated,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT,.fd=dup(b->fd)};
 if(imp.fd<0){rc=VK_ERROR_OUT_OF_HOST_MEMORY;goto fail;}
 VkMemoryAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.pNext=&imp,.allocationSize=b->size,.memoryTypeIndex=__builtin_ctz(req.memoryTypeBits&fp.memoryTypeBits)};
 rc=PROC(d,AllocateMemory)(d,&ai,NULL,&m->memory);if(rc!=VK_SUCCESS){close(imp.fd);goto fail;}
 rc=PROC(d,BindImageMemory)(d,m->image,m->memory,0);if(rc!=VK_SUCCESS)goto fail;
 if(PROC(d,GetFenceFdKHR)){
  VkExportFenceCreateInfo exportInfo={.sType=VK_STRUCTURE_TYPE_EXPORT_FENCE_CREATE_INFO,
      .handleTypes=VK_EXTERNAL_FENCE_HANDLE_TYPE_SYNC_FD_BIT};
  VkFenceCreateInfo fi={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO,.pNext=&exportInfo};
  VkFence fence;
  rc=PROC(d,CreateFence)(d,&fi,NULL,&fence);
  if(rc==VK_SUCCESS)m->releaseFence=fence;
  else if(rc==VK_ERROR_DEVICE_LOST)goto fail;
 }
 *out=m->image;
 pthread_mutex_lock(&lock);m->next=imports;imports=m;pthread_mutex_unlock(&lock);
 return VK_SUCCESS;
fail:
 PROC(d,DestroyImage)(d,m->image,cb);
 if(m->memory)PROC(d,FreeMemory)(d,m->memory,NULL);
 free(m);return rc;
}
static void destroyImage(VkDevice d,VkImage i,const VkAllocationCallbacks* cb){
 pthread_mutex_lock(&lock);
 Memory** p=&imports;while(*p&&((*p)->device!=d||(*p)->image!=i))p=&(*p)->next;
 Memory* m=*p;if(m)*p=m->next;
 pthread_mutex_unlock(&lock);
 PROC(d,DestroyImage)(d,i,cb);
 if(m){
  if(m->releaseFence)PROC(d,DestroyFence)(d,m->releaseFence,NULL);
  PROC(d,FreeMemory)(d,m->memory,NULL);free(m);}
}
static PFN_vkVoidFunction special(const char* name){
 #define MAP(n,f) if(!strcmp(name,"vk"#n))return (PFN_vkVoidFunction)f
 MAP(CreateImage,image);MAP(DestroyImage,destroyImage);
 MAP(GetSwapchainGrallocUsageOHOS,usage);MAP(AcquireImageOHOS,acquire);MAP(QueueSignalReleaseImageOHOS,release);
 return NULL;
}
static PFN_vkVoidFunction gdpa(VkDevice d,const char* name){
 PFN_vkVoidFunction p=special(name);return p?p:realGetDeviceProcAddr(d,name);
}
