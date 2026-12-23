#ifndef PANTHER_TEST_FRAMES
#define PANTHER_TEST_FRAMES 32
#endif
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <stdbool.h>
#include <native_window/external_window.h>
#include <multimedia/image_framework/image/image_receiver_native.h>
#include <vulkan/vulkan_ohos.h>
#include <unistd.h>
static int present(VkInstance i,VkPhysicalDevice p,VkDevice d,VkQueue queue){
 OH_ImageReceiverOptions *opt=NULL;OH_ImageReceiverNative *rx=NULL;
 CHECK(OH_ImageReceiverOptions_Create(&opt));
 Image_Size sz={1080,2400};
 CHECK(OH_ImageReceiverOptions_SetSize(opt,sz));CHECK(OH_ImageReceiverOptions_SetCapacity(opt,5));
 CHECK(OH_ImageReceiverNative_Create(opt,&rx));
 uint64_t id=0;CHECK(OH_ImageReceiverNative_GetReceivingSurfaceId(rx,&id));
 OHNativeWindow* win=NULL;CHECK(OH_NativeWindow_CreateNativeWindowFromSurfaceId(id,&win));
 VkSurfaceCreateInfoOHOS s={.sType=VK_STRUCTURE_TYPE_SURFACE_CREATE_INFO_OHOS,.window=win};
 VkSurfaceKHR surface;CHECK(vkCreateSurfaceOHOS(i,&s,NULL,&surface));
 VkSurfaceCapabilitiesKHR caps;CHECK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(p,surface,&caps));
 printf("caps %ux%u count %u..%u usage %x\n",caps.currentExtent.width,caps.currentExtent.height,caps.minImageCount,caps.maxImageCount,caps.supportedUsageFlags);
 VkSwapchainCreateInfoKHR ci={.sType=VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR,.surface=surface,.minImageCount=caps.minImageCount,
 .imageFormat=VK_FORMAT_R8G8B8A8_UNORM,.imageColorSpace=VK_COLOR_SPACE_SRGB_NONLINEAR_KHR,.imageExtent={1080,2400},.imageArrayLayers=1,
 .imageUsage=VK_IMAGE_USAGE_TRANSFER_DST_BIT|VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT,.imageSharingMode=VK_SHARING_MODE_EXCLUSIVE,
 .preTransform=caps.currentTransform,.compositeAlpha=VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR,.presentMode=VK_PRESENT_MODE_FIFO_KHR,.clipped=VK_TRUE};
 VkSwapchainKHR swap;CHECK(vkCreateSwapchainKHR(d,&ci,NULL,&swap));
 VkImage images[16];uint32_t count=16;CHECK(vkGetSwapchainImagesKHR(d,swap,&count,images));printf("swapchain %u\n",count);
 VkCommandPoolCreateInfo poolinfo={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
 VkCommandPool pool;CHECK(vkCreateCommandPool(d,&poolinfo,NULL,&pool));
 VkCommandBufferAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.commandBufferCount=1};
 VkCommandBuffer cmd;CHECK(vkAllocateCommandBuffers(d,&ai,&cmd));
 VkSemaphoreCreateInfo si={.sType=VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
 VkSemaphore ready,done;CHECK(vkCreateSemaphore(d,&si,NULL,&ready));CHECK(vkCreateSemaphore(d,&si,NULL,&done));
 VkFenceCreateInfo fenceInfo={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
 VkFence rendered;CHECK(vkCreateFence(d,&fenceInfo,NULL,&rendered));
 for(int frame=0;frame<PANTHER_TEST_FRAMES;frame++){
 uint32_t index=0;CHECK(vkAcquireNextImageKHR(d,swap,1000000000ULL,ready,VK_NULL_HANDLE,&index));
 VkCommandBufferBeginInfo bi={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
 CHECK(vkBeginCommandBuffer(cmd,&bi));
 VkImageMemoryBarrier barrier={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,.image=images[index],.newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
 .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1}};
 vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,NULL,0,NULL,1,&barrier);
 VkClearColorValue color={.float32={frame&1,0,!(frame&1),1}};
 vkCmdClearColorImage(cmd,images[index],barrier.newLayout,&color,1,&barrier.subresourceRange);
 barrier.oldLayout=barrier.newLayout;barrier.newLayout=VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;barrier.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;barrier.dstAccessMask=0;
 vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,0,0,NULL,0,NULL,1,&barrier);
 CHECK(vkEndCommandBuffer(cmd));
 VkPipelineStageFlags stage=VK_PIPELINE_STAGE_TRANSFER_BIT;
 VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.waitSemaphoreCount=1,.pWaitSemaphores=&ready,.pWaitDstStageMask=&stage,.commandBufferCount=1,.pCommandBuffers=&cmd,.signalSemaphoreCount=1,.pSignalSemaphores=&done};
 CHECK(vkQueueSubmit(queue,1,&submit,rendered));
 VkPresentInfoKHR pi={.sType=VK_STRUCTURE_TYPE_PRESENT_INFO_KHR,.waitSemaphoreCount=1,.pWaitSemaphores=&done,.swapchainCount=1,.pSwapchains=&swap,.pImageIndices=&index};
 CHECK(vkQueuePresentKHR(queue,&pi));
 OH_ImageNative *image=NULL;CHECK(OH_ImageReceiverNative_ReadNextImage(rx,&image));
 uint32_t types[16],*arr=types;size_t cnt=16;CHECK(OH_ImageNative_GetComponentTypes(image,&arr,&cnt));
 if(!cnt)return 8;
 OH_NativeBuffer* buf=NULL;CHECK(OH_ImageNative_GetByteBuffer(image,arr[0],&buf));
 OH_NativeBuffer_Config cfg;OH_NativeBuffer_GetConfig(buf,&cfg);
 if(cfg.width!=1080||cfg.height!=2400||cfg.stride<4320)return 6;
 void* ptr=NULL;CHECK(OH_NativeBuffer_Map(buf,&ptr));
 OHNativeWindowBuffer* nw=OH_NativeWindow_CreateNativeWindowBufferFromNativeBuffer(buf);
 BufferHandle* bh=OH_NativeWindow_GetBufferHandleFromNative(nw);
 struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_READ};
 CHECK(ioctl(bh->fd,DMA_BUF_IOCTL_SYNC,&sync));
 unsigned want=(frame&1)?0xff0000ff:0xffff0000;
 for(int y=0;y<2400;y++)for(int x=0;x<1080;x++){
 unsigned got=*(unsigned*)((char*)ptr+cfg.stride*y+x*4);
 if(got!=want){printf("bad %d (%d,%d) %x want %x pitch=%d\n",frame,x,y,got,want,cfg.stride);return 5;}
 }
 sync.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_READ;CHECK(ioctl(bh->fd,DMA_BUF_IOCTL_SYNC,&sync));
 OH_NativeWindow_DestroyNativeWindowBuffer(nw);
 CHECK(OH_NativeBuffer_Unmap(buf));CHECK(OH_ImageNative_Release(image));
 // Wait only after checking consumer pixels, before reusing the command buffer.
 CHECK(vkWaitForFences(d,1,&rendered,VK_TRUE,1000000000ULL));
 CHECK(vkResetFences(d,1,&rendered));
 }
 CHECK(vkQueueWaitIdle(queue));vkDestroyFence(d,rendered,NULL);
 vkDestroySemaphore(d,ready,NULL);vkDestroySemaphore(d,done,NULL);vkDestroyCommandPool(d,pool,NULL);
 vkDestroySwapchainKHR(d,swap,NULL);vkDestroySurfaceKHR(i,surface,NULL);
 OH_NativeWindow_DestroyNativeWindow(win);CHECK(OH_ImageReceiverNative_Release(rx));CHECK(OH_ImageReceiverOptions_Release(opt));
 printf("verified OHOS swapchain %dx1080x2400\n",PANTHER_TEST_FRAMES);return 0;
}
