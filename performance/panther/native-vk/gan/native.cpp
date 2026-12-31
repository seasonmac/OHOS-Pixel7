#include "include/core/SkCanvas.h"
#include "include/gpu/ganesh/SkImageGanesh.h"
#include "include/core/SkSurface.h"
#include "include/core/SkBitmap.h"
#include "include/gpu/ganesh/GrDirectContext.h"
#include "include/gpu/ganesh/SkSurfaceGanesh.h"
#include "include/gpu/ganesh/vk/GrVkDirectContext.h"
#include "include/gpu/vk/VulkanBackendContext.h"
#include "include/gpu/vk/VulkanExtensions.h"
#include "include/gpu/vk/VulkanMemoryAllocator.h"
#include "include/gpu/ganesh/GrBackendSurface.h"
#include "include/gpu/ganesh/vk/GrVkBackendSurface.h"
#include "include/gpu/ganesh/vk/GrVkTypes.h"
#include <cstdio>
static sk_sp<GrDirectContext> context;
static VkQueue queue;
static VkDevice device;
static PFN_vkGetDeviceProcAddr get;
extern "C" __attribute__((visibility("default"))) int startSkia(VkInstance i, VkPhysicalDevice p, VkDevice d, VkQueue q, uint32_t index,
    PFN_vkGetInstanceProcAddr gi, PFN_vkGetDeviceProcAddr gd) {
    skgpu::VulkanBackendContext b;
    b.fInstance=i; b.fPhysicalDevice=p; b.fDevice=d; b.fQueue=q;
    b.fGraphicsQueueIndex=index; b.fMaxAPIVersion=VK_API_VERSION_1_1;
    b.fGetProc=[=](const char* n,VkInstance inst,VkDevice dev){
        return dev ? gd(dev,n) : gi(inst ? inst : i,n);
    };
    const char* names[]={"VK_KHR_external_memory_fd","VK_EXT_external_memory_dma_buf","VK_EXT_image_drm_format_modifier"};
    skgpu::VulkanExtensions extensions;
    extensions.init(b.fGetProc,i,p,0,nullptr,3,names);
    b.fVkExtensions=&extensions;
    auto ctx=GrDirectContexts::MakeVulkan(b);
    if(!ctx){puts("no context");return 10;}

    context=std::move(ctx);
    queue=q;device=d;get=gd;
    return 0;
}
extern "C" int startDriver();
#include "include/core/SkColorSpace.h"
#include <unistd.h>
#include "include/core/SkPaint.h"
#include "include/gpu/ganesh/GrYUVABackendTextures.h"
struct VideoPlanes {
 GrBackendTexture textures[SkYUVAInfo::kMaxPlanes];
 void* refs[2]{};
 void (*drop)(void*)=nullptr;
 ~VideoPlanes(){ for(auto ref:refs)if(ref)drop(ref); }
};
// Caller retains the fd and must synchronize the buffer before and after access.
static int importBuffer(int fd,unsigned bytes,unsigned pitch,unsigned w,unsigned h,
    sk_sp<SkSurface>* out,sk_sp<SkImage>* input,bool bgra,bool opaque,VideoPlanes* video=nullptr,unsigned offset=0,const SkImageInfo* capture=nullptr,bool tenBit=false){
 if(tenBit&&(!input||out||bgra||video||offset||capture||(pitch&3)))return 1;
 if(!w||!h||w>8192||h>8192||pitch<(video?(offset?2:1):4)*w||pitch>65536||bytes<uint64_t(pitch)*h+offset||fd<0)return 1;
 static const int init=startDriver(); if(init||!context||context->abandoned())return 10;
 #define VK90(name) auto name=reinterpret_cast<PFN_vk##name>(get(device,"vk" #name)); if(!name)return 2
 VK90(CreateImage); VK90(GetImageMemoryRequirements); VK90(GetMemoryFdPropertiesKHR);
 VK90(AllocateMemory); VK90(BindImageMemory); VK90(DestroyImage); VK90(FreeMemory);
 #undef VK90
 VkSubresourceLayout plane{};plane.rowPitch=pitch;plane.offset=offset;
 VkImageDrmFormatModifierExplicitCreateInfoEXT mod{VK_STRUCTURE_TYPE_IMAGE_DRM_FORMAT_MODIFIER_EXPLICIT_CREATE_INFO_EXT};
 mod.drmFormatModifierPlaneCount=1; mod.pPlaneLayouts=&plane;
 VkExternalMemoryImageCreateInfo ext{VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO};
 ext.pNext=&mod;ext.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT;
 VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
 ci.pNext=&ext;ci.imageType=VK_IMAGE_TYPE_2D;ci.format=bgra?VK_FORMAT_B8G8R8A8_UNORM:VK_FORMAT_R8G8B8A8_UNORM;
 if(tenBit)ci.format=VK_FORMAT_A2B10G10R10_UNORM_PACK32;
 if(video)ci.format=offset?VK_FORMAT_R8G8_UNORM:VK_FORMAT_R8_UNORM;
 ci.extent={w,h,1};ci.mipLevels=ci.arrayLayers=1;ci.samples=VK_SAMPLE_COUNT_1_BIT;
 ci.tiling=VK_IMAGE_TILING_DRM_FORMAT_MODIFIER_EXT;
 ci.usage=((input||video)?VK_IMAGE_USAGE_SAMPLED_BIT:VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT)|VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT;
 ci.initialLayout=VK_IMAGE_LAYOUT_PREINITIALIZED;
 VkImage image{};VkDeviceMemory memory{};
 if(CreateImage(device,&ci,nullptr,&image))return 3;
 int result=[&]()->int{
    VkMemoryRequirements r{};GetImageMemoryRequirements(device,image,&r);
    VkMemoryFdPropertiesKHR f{VK_STRUCTURE_TYPE_MEMORY_FD_PROPERTIES_KHR};
    if(GetMemoryFdPropertiesKHR(device,VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT,fd,&f)||
       r.size>bytes||!(r.memoryTypeBits&f.memoryTypeBits))return 4;
    VkMemoryDedicatedAllocateInfo dedicated{VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO};
    dedicated.image=image;
    VkImportMemoryFdInfoKHR imp{VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR};
    imp.pNext=&dedicated;imp.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT;imp.fd=dup(fd);
    if(imp.fd<0)return 5;
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};ai.pNext=&imp;
    ai.allocationSize=bytes;ai.memoryTypeIndex=__builtin_ctz(r.memoryTypeBits&f.memoryTypeBits);
    if(AllocateMemory(device,&ai,nullptr,&memory)){close(imp.fd);return 6;}
    if(BindImageMemory(device,image,memory,0))return 7;
    GrVkImageInfo info{};info.fImage=image;info.fImageTiling=ci.tiling;info.fFormat=ci.format;
    info.fImageLayout=ci.initialLayout;info.fImageUsageFlags=ci.usage;info.fLevelCount=1;

    struct Allocation {
        VkImage image;
        VkDeviceMemory memory;
        PFN_vkDestroyImage destroy;
        PFN_vkFreeMemory release;
    };
    auto* allocation=new Allocation{image,memory,DestroyImage,FreeMemory};
    // Ganesh invokes release on failure too. The canvas may survive the frame.
    auto release=[](void* ptr){
            auto* a=static_cast<Allocation*>(ptr);
            a->destroy(device,a->image,nullptr);
            a->release(device,a->memory,nullptr);
            delete a;
    };
    if(video){
        const int index=offset?1:0;
        video->textures[index]=GrBackendTextures::MakeVk(w,h,info);
        video->refs[index]=allocation;
        video->drop=release;
        memory={};image={};
        return video->textures[index].isValid()?0:8;
    }
    if(input){
        auto tex=GrBackendTextures::MakeVk(w,h,info);
        *input=SkImages::BorrowTextureFrom(context.get(),tex,kTopLeft_GrSurfaceOrigin,
            tenBit?kRGBA_1010102_SkColorType:(bgra?kBGRA_8888_SkColorType:kRGBA_8888_SkColorType),
            opaque?kOpaque_SkAlphaType:kPremul_SkAlphaType,nullptr,release,allocation);
    }else{
        auto rt=GrBackendRenderTargets::MakeVk(w,h,info);
        *out=SkSurfaces::WrapBackendRenderTarget(context.get(),rt,kTopLeft_GrSurfaceOrigin,
            kRGBA_8888_SkColorType,capture?capture->refColorSpace():nullptr,nullptr,release,allocation);
    }
    memory={};image={};
    return (input?bool(*input):bool(*out))?0:8;
 }();
 if(image)DestroyImage(device,image,nullptr);
 if(memory)FreeMemory(device,memory,nullptr);
 return result;
}
extern "C" __attribute__((visibility("default"))) int pantherBeginSized(
 int fd,unsigned bytes,unsigned pitch,unsigned width,unsigned height,sk_sp<SkSurface>* out){
 if(!out || (pitch&3))return 1;
 return importBuffer(fd,bytes,pitch,width,height,out,nullptr,false,false);
}
extern "C" __attribute__((visibility("default"))) int pantherBegin(int fd,unsigned bytes,unsigned pitch,sk_sp<SkSurface>* out){
 if(!out||(pitch!=4352&&pitch!=4320))return 1;
 return importBuffer(fd,bytes,pitch,1080,2400,out,nullptr,false,false);
}
extern "C" __attribute__((visibility("default"))) int pantherSample(int fd,unsigned bytes,unsigned pitch,unsigned w,unsigned h,
    bool bgra,bool opaque,sk_sp<SkImage>* img){
 if(!img||!context)return 1;
 return importBuffer(fd,bytes,pitch,w,h,nullptr,img,bgra,opaque);
}
// Keep the legacy 8-bit entry point and its ABI unchanged.
extern "C" __attribute__((visibility("default"))) int pantherSample1010102(
    int fd,unsigned bytes,unsigned pitch,unsigned w,unsigned h,bool opaque,sk_sp<SkImage>* img){
 if(!img||!context)return 1;
 return importBuffer(fd,bytes,pitch,w,h,nullptr,img,false,opaque,nullptr,0,nullptr,true);
}
extern "C" __attribute__((visibility("default"))) int pantherEnd() {
 context->flushAndSubmit(GrSyncCpu::kYes);
 return context->abandoned()?9:0;
}
extern "C" __attribute__((visibility("default"))) int checkDrawSized(int fd,int bytes,int pitch,int w,int h) {
 sk_sp<SkSurface> surface;
 int rc=pantherBeginSized(fd,bytes,pitch,w,h,&surface);
 if(rc)return rc;
 auto c=surface->getCanvas();
 c->clear(SK_ColorBLUE);
 SkPaint paint;paint.setColor(SK_ColorRED);
 c->drawRect(SkRect::MakeXYWH(w/4,h/4,w/2,h/2),paint);
 return pantherEnd();
}

extern "C" __attribute__((visibility("default"))) int checkSampleSized(int fd,int dest,int bytes,int pitch,int w,int h){
 int rc=checkDrawSized(fd,bytes,pitch,w,h);
 if(rc)return rc;
 sk_sp<SkSurface> surface;
 sk_sp<SkImage> image;
 rc=pantherBeginSized(dest,bytes,pitch,w,h,&surface);
 if(rc)return rc;
 rc=pantherSample(fd,bytes,pitch,w,h,false,false,&image);
 if(rc)return 20+rc;
 auto canvas=surface->getCanvas();
 canvas->clear(SK_ColorGREEN);
 canvas->drawImage(image,0,0);
 return pantherEnd();
}

extern "C" __attribute__((visibility("default"))) int checkDraw(int fd,int bytes,int pitch){
 return checkDrawSized(fd,bytes,pitch,1080,2400);
}
extern "C" __attribute__((visibility("default"))) int checkSample(int fd,int dest,int bytes,int pitch){
 return checkSampleSized(fd,dest,bytes,pitch,1080,2400);
}

extern "C" __attribute__((visibility("default"))) int pantherVideo(int fd,unsigned bytes,unsigned pitch,
 unsigned w,unsigned h,bool vu,sk_sp<SkImage>* out){
 if(!out||!context||!w||!h||((w|h)&1)||w>4096||h>4096||pitch<w||pitch>8192||
    uint64_t(pitch)*h*3/2>bytes)return 1;
 auto planes=new VideoPlanes;
 int rc=importBuffer(fd,bytes,pitch,w,h,nullptr,nullptr,false,false,planes);
 if(rc){delete planes;return 10+rc;}
 rc=importBuffer(fd,bytes,pitch,w/2,h/2,nullptr,nullptr,false,false,planes,pitch*h);
 if(rc){delete planes;return 30+rc;}
 using Config=SkYUVAInfo::PlaneConfig;
 SkYUVAInfo info({int(w),int(h)},vu?Config::kY_VU:Config::kY_UV,
                 SkYUVAInfo::Subsampling::k420,kJPEG_Full_SkYUVColorSpace);
 GrYUVABackendTextures textures(info,planes->textures,kTopLeft_GrSurfaceOrigin);
 if(!textures.isValid()){delete planes;return 50;}
 *out=SkImages::TextureFromYUVATextures(context.get(),textures,nullptr,
    [](void* data){delete static_cast<VideoPlanes*>(data);},planes);
 return *out?0:51;
}
extern "C" __attribute__((visibility("default"))) int checkVideo(int fd,int dest,int w,int h,int pitch,int vu){
 sk_sp<SkSurface> surface;
 sk_sp<SkImage> image;
 int rc=pantherBeginSized(dest,pitch*4*h,pitch*4,w,h,&surface);
 if(rc)return 100+rc;
 rc=pantherVideo(fd,pitch*h*3/2,pitch,w,h,vu,&image);
 if(rc)return rc;
 auto c=surface->getCanvas();
 c->clear(SK_ColorGREEN);
 c->drawImage(image,0,0);
 return pantherEnd();
}

// A queue fence covers Ganesh submissions before this marker on the same queue.
// Exporting a sync_file transfers the fence payload and resets the VkFence.
// Called only by the thread owning the Ganesh context.
extern "C" __attribute__((visibility("default"))) int pantherSubmit(int* releaseFd){
 if(!releaseFd || !context || context->abandoned())return 9;
 *releaseFd=-1;
 static auto create=reinterpret_cast<PFN_vkCreateFence>(get(device,"vkCreateFence"));
 static auto exportFd=reinterpret_cast<PFN_vkGetFenceFdKHR>(get(device,"vkGetFenceFdKHR"));
 static auto submit=reinterpret_cast<PFN_vkQueueSubmit>(get(device,"vkQueueSubmit"));
 static auto idle=reinterpret_cast<PFN_vkQueueWaitIdle>(get(device,"vkQueueWaitIdle"));
 static auto destroy=reinterpret_cast<PFN_vkDestroyFence>(get(device,"vkDestroyFence"));
 static VkFence marker{};
 if(!create||!exportFd||!submit||!idle||!destroy)return pantherEnd();
 if(!marker){
  VkExportFenceCreateInfo ext{VK_STRUCTURE_TYPE_EXPORT_FENCE_CREATE_INFO};
  ext.handleTypes=VK_EXTERNAL_FENCE_HANDLE_TYPE_SYNC_FD_BIT;
  VkFenceCreateInfo ci{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
  ci.pNext=&ext;
  VkFence fence{};
  if(create(device,&ci,nullptr,&fence)!=VK_SUCCESS)return pantherEnd();
  marker=fence;
 }
 context->flush();
 if(!context->submit(GrSyncCpu::kNo)||context->abandoned())return 9;
 VkSubmitInfo info{VK_STRUCTURE_TYPE_SUBMIT_INFO};
 auto rc=submit(queue,1,&info,marker);
 if(rc==VK_SUCCESS){
  VkFenceGetFdInfoKHR fi{VK_STRUCTURE_TYPE_FENCE_GET_FD_INFO_KHR};
  fi.fence=marker;
  fi.handleType=VK_EXTERNAL_FENCE_HANDLE_TYPE_SYNC_FD_BIT;
  int fd=-1;
  rc=exportFd(device,&fi,&fd);
  if(rc==VK_SUCCESS){*releaseFd=fd;return 0;}
 }
 // Export failed. Never hand an unfinished buffer to the display without a fence.
 if(rc==VK_ERROR_DEVICE_LOST||idle(queue)!=VK_SUCCESS)return 9;
 destroy(device,marker,nullptr);
 marker=VK_NULL_HANDLE;
 return 0;
}

extern "C" __attribute__((visibility("default"))) int checkAsync(int fd,int bytes,int pitch,int phase,int* fence){
 sk_sp<SkSurface> surface;
 int rc=pantherBeginSized(fd,bytes,pitch,1080,2400,&surface);
 if(rc)return rc;
 surface->getCanvas()->clear(phase?SK_ColorRED:SK_ColorBLUE);
 return pantherSubmit(fence);
}

// Preserve the capture surface color space during composition, including P3.
extern "C" __attribute__((visibility("default"))) int pantherCapture(int fd,unsigned bytes,
 unsigned pitch,const SkImageInfo* info,sk_sp<SkSurface>* out){
 if(!context || !info || !out || info->colorType()!=kRGBA_8888_SkColorType ||
    info->alphaType()!=kPremul_SkAlphaType || (pitch&3))return 1;
 return importBuffer(fd,bytes,pitch,info->width(),info->height(),out,nullptr,false,false,nullptr,0,info);
}
