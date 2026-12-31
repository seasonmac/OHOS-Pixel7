// Standalone only. Exercise the real importer without replacing RenderService libraries.
#include "native.cpp"
#include <fcntl.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <sys/ioctl.h>
#include <sys/mman.h>

static int syncBuffer(int fd,uint64_t flags) {
    dma_buf_sync sync{flags};
    return ioctl(fd,DMA_BUF_IOCTL_SYNC,&sync);
}

static uint32_t pixel(unsigned x,unsigned y,unsigned t) {
    unsigned a=t%2?3:((x/89+y/127+t)%4);
    unsigned r=((x+t*81)&1023)*a/3;
    unsigned g=((y+97*t)&1023)*a/3;
    unsigned b=((x+3*y+107*t)&1023)*a/3;
    return r|(g<<10)|(b<<20)|(a<<30);
}

int main() {
    setbuf(stdout,nullptr);
    constexpr unsigned w=1080,h=2292,stride=1088,pitch=stride*4,size=pitch*h;
    int heap=open("/dev/dma_heap/system",O_RDONLY|O_CLOEXEC);
    if(heap<0)return 1;
    dma_heap_allocation_data a{};
    a.len=size;
    a.fd_flags=O_RDWR|O_CLOEXEC;
    if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 2;
    int src=a.fd;
    a.fd=0;
    if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a))return 3;
    int dst=a.fd;
    close(heap);
    auto in=static_cast<uint32_t*>(mmap(nullptr,size,PROT_WRITE,MAP_SHARED,src,0));
    auto out=static_cast<uint32_t*>(mmap(nullptr,size,PROT_READ,MAP_SHARED,dst,0));
    if(in==MAP_FAILED||out==MAP_FAILED)return 4;
    for(unsigned t=0;t<8;++t) {
        if(syncBuffer(src,DMA_BUF_SYNC_WRITE|DMA_BUF_SYNC_START))return 5;
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<stride;++x)
            in[y*stride+x]=x<w?pixel(x,y,t):0xffffffff;
        if(syncBuffer(src,DMA_BUF_SYNC_WRITE|DMA_BUF_SYNC_END))return 6;
        sk_sp<SkSurface> surface;
        sk_sp<SkImage> image;
        int rc=pantherBeginSized(dst,size,pitch,w,h,&surface);
        if(rc){printf("destination=%d\n",rc);return 7;}
        if(!pantherSample1010102(src,size-1,pitch,w,h,true,&image)||
           !pantherSample1010102(src,size,pitch-1,w,h,true,&image))return 8;
        rc=pantherSample1010102(src,size,pitch,w,h,t%2,&image);
        if(rc||!image){printf("sample=%d\n",rc);return 9;}
        auto canvas=surface->getCanvas();
        canvas->clear(SK_ColorGREEN);
        canvas->drawImage(image,0,0);
        if(pantherEnd())return 10;
        if(syncBuffer(dst,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START))return 11;
        unsigned delta=0;
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x) {
            uint32_t p=pixel(x,y,t),c=out[y*stride+x];
            if((c>>24)!=255)return 12;
            for(unsigned k=0;k<3;++k) {
                int expected=(((p>>(10*k))&1023)*255+511)/1023;
                if(k==1)expected+=85*(3-(p>>30));
                unsigned diff=abs(int((c>>(8*k))&255)-expected);
                if(diff>delta)delta=diff;
            }
        }
        if(syncBuffer(dst,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END))return 13;
        printf("frame=%u max_error=%u\n",t,delta);
        if(delta>1)return 14;
    }
    if(checkSampleSized(src,dst,size,pitch,w,h))return 15;
    if(syncBuffer(dst,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START))return 16;
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x) {
        bool center=x>=w/4&&x<3*w/4&&y>=h/4&&y<3*h/4;
        if(out[y*stride+x]!=(center?0xff0000ffu:0xffff0000u))return 17;
    }
    if(syncBuffer(dst,DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END))return 18;
    puts("PASS RGBA8");
    munmap(in,size);munmap(out,size);
    close(src);close(dst);
    puts("PASS packed10");
}
