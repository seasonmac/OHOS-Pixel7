#include <dlfcn.h>
#include <fcntl.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <poll.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

int main(void){
 setbuf(stdout,NULL);
 void *lib=dlopen("libpanther_vk.so",RTLD_NOW);
 if(!lib){puts(dlerror());return 1;}
 int (*draw)(int,int,int,int,int*)=dlsym(lib,"checkAsync");
 if(!draw)return 2;
 const int pitch=4352, size=pitch*2400;
 int heap=open("/dev/dma_heap/system",O_RDONLY|O_CLOEXEC);
 if(heap<0)return 3;
 unsigned* ptr[3];
 int buf[3],fence[3],pending=0;
 for(int i=0;i<3;i++){
  struct dma_heap_allocation_data a={.len=size,.fd_flags=O_RDWR|O_CLOEXEC};
  if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 4;
  buf[i]=a.fd;
  ptr[i]=mmap(NULL,size,PROT_READ,MAP_SHARED,a.fd,0);
  if(ptr[i]==MAP_FAILED)return 5;
 }
 for(int frame=0;frame<96;frame+=3){
  for(int i=0;i<3;i++){
   int rc=draw(buf[i],size,pitch,(frame+i)&1,&fence[i]);
   if(rc||fence[i]<0){printf("submit error=%d fd=%d\n",rc,fence[i]);return 6;}
   struct pollfd p={fence[i],POLLIN,0};
   if(poll(&p,1,0)==0)++pending;
  }
  for(int i=0;i<3;i++){
   struct pollfd p={fence[i],POLLIN,0};
   if(poll(&p,1,3000)!=1 || p.revents!=POLLIN)return 7;
   close(fence[i]);
   struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_READ};
   if(ioctl(buf[i],DMA_BUF_IOCTL_SYNC,&sync))return 8;
   unsigned expected=((frame+i)&1)?0xff0000ff:0xffff0000;
   for(int y=0;y<2400;y++)for(int x=0;x<1080;x++)
    if(ptr[i][y*1088+x]!=expected){printf("bad frame=%d x=%d y=%d\n",frame+i,x,y);return 9;}
   sync.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_READ;
   if(ioctl(buf[i],DMA_BUF_IOCTL_SYNC,&sync))return 10;
  }
 }
 printf("verified 96 fenced Ganesh frames pending=%d\n",pending);
 return 0;
}
