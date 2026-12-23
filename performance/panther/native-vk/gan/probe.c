#include <dlfcn.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <unistd.h>
#include <stdlib.h>
int main(int argc,char**argv){
 int w=argc>1?atoi(argv[1]):1080,h=argc>2?atoi(argv[2]):2400;
 if(w<4||h<4||w>4096||h>4096||w%4||h%4)return 10;
 setbuf(stdout,0);puts("OHOS native Vulkan Ganesh");
 void *handle=dlopen("libpanther_vk.so",RTLD_NOW);
 if(!handle){puts(dlerror());return 1;}
 int (*check)(int,int,int,int,int,int)=dlsym(handle,"checkSampleSized");
 if(!check){puts(dlerror());return 2;}
 int heap=open("/dev/dma_heap/system",O_RDONLY|O_CLOEXEC);
 if(heap<0)return 3;
 int pitch=((w+15)&~15)*4, size=pitch*h;
 struct dma_heap_allocation_data a={.len=size,.fd_flags=O_RDWR|O_CLOEXEC};
 if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 4;
 int src=a.fd;a.fd=0;if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 4;
 unsigned *p=mmap(0,size,PROT_READ,MAP_SHARED,a.fd,0);
 if(p==MAP_FAILED)return 5;
 for(int t=0;t<8;t++){
 int ret=check(src,a.fd,size,pitch,w,h);printf("draw=%d\n",ret);if(ret)return 6;
 struct dma_buf_sync s={.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START};
 if(ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&s))return 7;
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
 unsigned color=p[y*(pitch/4)+x],want=(y>=h/4&&y<3*h/4&&x>=w/4&&x<3*w/4)?0xff0000ff:0xffff0000;
 if(color!=want){printf("bad %d,%d %x want %x\n",x,y,color,want);return 8;}
 }
 s.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
 if(ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&s))return 9;
 }
 puts("verified 8 frames");
 return 0;
}
