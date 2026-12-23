#include <dlfcn.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <unistd.h>
#include <stdlib.h>
static int syncbuf(int fd,int flags){
 struct dma_buf_sync s={.flags=flags};
 return ioctl(fd,DMA_BUF_IOCTL_SYNC,&s);
}
static int clamp(int n){return n<0?0:n>255?255:n;}
static int pattern(int x,int y,int t){return (x/64+y/64+t/2)&1;}
int main(int argc,char **argv){
 setbuf(stdout,NULL);
 void *lib=dlopen("libpanther_vk.so",RTLD_NOW);
 if(!lib){puts(dlerror());return 1;}
 int (*draw)(int,int,int,int,int,int)=dlsym(lib,"checkVideo");
 if(!draw)return 2;
 int heap=open("/dev/dma_heap/system",O_RDONLY|O_CLOEXEC);
 int w=argc>1?atoi(argv[1]):1280,h=argc>2?atoi(argv[2]):720;
 if(w<16||w>4096||h<16||h>4096||((w|h)&1))return 3;
 int pitch=(w+63)&~63,len=pitch*h;
 struct dma_heap_allocation_data a={.len=len*3/2,.fd_flags=O_RDWR|O_CLOEXEC};
 if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 4;
 int src=a.fd;a.fd=0;a.len=len*4;
 if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 4;
 unsigned char* yuv=mmap(NULL,len*3/2,PROT_READ|PROT_WRITE,MAP_SHARED,src,0);
 unsigned char* rgba=mmap(NULL,len*4,PROT_READ,MAP_SHARED,a.fd,0);
 if(yuv==MAP_FAILED||rgba==MAP_FAILED)return 5;
 for(int t=0;t<8;t++){
  int vu=t&1;
  if(syncbuf(src,DMA_BUF_SYNC_WRITE|DMA_BUF_SYNC_START))return 6;
  for(int y=0;y<h;y++)for(int x=0;x<w;x++){
   int red=((y/64+x/64+t/2)&1);
   yuv[y*pitch+x]=red?76:29;
   if(!((x|y)&1)){
    int off=len+y/2*pitch+x;
    yuv[off+vu]=red?85:255;
    yuv[off+1-vu]=red?255:107;
   }
  }
  if(syncbuf(src,DMA_BUF_SYNC_WRITE|DMA_BUF_SYNC_END))return 7;
  int rc=draw(src,a.fd,w,h,pitch,vu);
  if(rc){printf("draw error=%d\n",rc);return 8;}
  if(syncbuf(a.fd,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START))return 9;
  for(int y=0;y<h;y++)for(int x=0;x<w;x++){
   unsigned char* c=rgba+4*(y*pitch+x);
   int red=((y/64+x/64+t/2)&1);
   // Centered 4:2:0 samples. Across a chroma edge the nearest sample
   // contributes 3/4 on each axis. Luma remains at full resolution.
   int nx=x+((x&1)?1:-1),ny=y+((y&1)?1:-1);
   if(nx<0||nx>=w)nx=x;
   if(ny<0||ny>=h)ny=y;
   float mix=(9*red+3*pattern(nx,y,t)+3*pattern(x,ny,t)+pattern(nx,ny,t))/16.f;
   float Y=red?76:29,U=127-170*mix,V=-21+148*mix;
   int r=clamp(Y+1.402f*V+0.5f),g=clamp(Y-0.344136f*U-0.714136f*V+0.5f),b=clamp(Y+1.772f*U+0.5f);
   if(abs(c[0]-r)>4||abs(c[1]-g)>4||abs(c[2]-b)>4||c[3]!=255){
    printf("expected %d %d %d\n",r,g,b);
    printf("bad %d %d,%d rgba %d %d %d %d red=%d\n",t,x,y,c[0],c[1],c[2],c[3],red);return 10;
   }
  }
  if(syncbuf(a.fd,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END))return 11;
 }
 printf("verified NV12/NV21 %dx%d pitch=%d 8 frames\n",w,h,pitch);
 return 0;
}
