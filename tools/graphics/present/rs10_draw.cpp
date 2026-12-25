#include "include/core/SkCanvas.h"
#include "include/core/SkSurface.h"
#include "include/core/SkImage.h"
#include <fcntl.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <cstdio>
#include <dlfcn.h>
#include <cstring>

extern "C" int pantherBeginSized(int,unsigned,unsigned,unsigned,unsigned,sk_sp<SkSurface>*);
extern "C" int pantherSample1010102(int,unsigned,unsigned,unsigned,unsigned,bool,sk_sp<SkImage>*);
extern "C" int pantherEnd();
extern "C" int sampleBuffer(int src,int bytes,int pitch,int w,int h,unsigned frame)
{
    if(!frame){
        Dl_info info{};
        if(!dladdr(reinterpret_cast<void*>(pantherSample1010102),&info) || !info.dli_fname ||
            !strstr(info.dli_fname,"/data/local/tmp/rsqueue.")) return 10;
        printf("importer=%s\n",info.dli_fname);
    }
    if(frame>=32 || w!=1080 || h!=2292 || pitch!=4352 || bytes<pitch*h) return 11;
    int heap=open("/dev/dma_heap/system",O_RDONLY|O_CLOEXEC);
    if(heap<0) return 1;
    dma_heap_allocation_data a{};
    a.len=bytes;
    a.fd_flags=O_RDWR|O_CLOEXEC;
    if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a)) return 2;
    close(heap);
    int dst=a.fd;
    sk_sp<SkSurface> surface;
    sk_sp<SkImage> image;
    if(pantherBeginSized(dst,bytes,pitch,w,h,&surface) || !surface) return 3;
    if(pantherSample1010102(src,bytes,pitch,w,h,true,&image) || !image) return 4;
    surface->getCanvas()->drawImage(image,0,0);
    if(pantherEnd()) return 5;
    auto out=static_cast<uint32_t*>(mmap(nullptr,bytes,PROT_READ,MAP_SHARED,dst,0));
    if(out==MAP_FAILED) return 6;
    dma_buf_sync sync{DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START};
    if(ioctl(dst,DMA_BUF_IOCTL_SYNC,&sync)) return 7;
    const int gray[]={20,46,77,112,148};
    int delta=0;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x){
        int level=(x>=480 && x<600 && y>=1600 && y<1720)?frame/30:x/216;
        auto pixel=out[y*(pitch/4)+x];
        if((pixel>>24)!=255) return 8;
        for(int k=0;k<3;++k){
            int diff=abs(int((pixel>>(8*k))&255)-gray[level]);
            if(diff>delta) delta=diff;
        }
    }
    sync.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
    if(ioctl(dst,DMA_BUF_IOCTL_SYNC,&sync)) return 9;
    printf("readback=%u delta=%d\n",frame,delta);
    munmap(out,bytes);
    close(dst);
    return delta>1;
}
