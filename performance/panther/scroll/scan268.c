// Stable screen region signatures for scrolling trials, excluding status and navigation bars.
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdint.h>
#include <time.h>
#include <sys/stat.h>
struct mapping { int fd; dev_t device; ino_t inode; size_t size; uint32_t *px; };
static struct mapping maps[8];
static unsigned used;
static struct mapping *lookup(int fd,size_t size){
 struct stat st;
 if(fstat(fd,&st)<0)exit(9);
 for(unsigned i=0;i<used;i++){
    struct mapping *m=maps+i;
    if(st.st_ino && m->device==st.st_dev && m->inode==st.st_ino && m->size==size){
        close(fd);
        return m;
    }
 }
 if(used>=8)exit(8);
 struct mapping *m=maps+used++;
 m->device=st.st_dev; m->inode=st.st_ino; m->size=size; m->fd=fd;
 m->px=mmap(NULL,size,PROT_READ,MAP_SHARED,fd,0);
 if(m->px==MAP_FAILED)exit(7);
 return m;
}
static long long now(void){
 struct timespec t;
 if(clock_gettime(CLOCK_MONOTONIC,&t))exit(1);
 return t.tv_sec*1000000LL+t.tv_nsec/1000;
}
static int count(void){
 char s[40]={0};
 int fd=open("/sys/kernel/debug/dri/0/crtc-0/te_count",O_RDONLY);
 if(fd<0 || read(fd,s,sizeof(s)-1)<=0)exit(2);
 close(fd);return atoi(s);
}
static unsigned plane(int dev){
 struct drm_mode_get_plane p={.plane_id=48};
 if(ioctl(dev,DRM_IOCTL_MODE_GETPLANE,&p)<0){perror("plane");exit(3);}
 return p.fb_id;
}
#define CHECK(a) do{if((a)<0){perror(#a);exit(4);}}while(0)
int main(int argc,char**argv){
 if(argc!=2)return 1;
 int secs=atoi(argv[1]);
 if(secs<1||secs>12)return 1;
 int dev=open("/dev/dri/card0",O_RDWR|O_CLOEXEC);
 CHECK(dev);
 int prev=count();
 long long start=now();
 printf("START %lld %d\n",start,prev);
 while(now()-start<secs*1000000LL){
    int value=count();
    if(value==prev){usleep(380);continue;}
    prev=value;
    usleep(600);
    long long t=now();
    unsigned id=plane(dev);
    if(!id)return 5;
    struct drm_mode_fb_cmd2 f={.fb_id=id};
    CHECK(ioctl(dev,DRM_IOCTL_MODE_GETFB2,&f));
    if(!f.handles[0] || (f.width!=1080&&f.width!=1088)||f.height!=2400||f.pitches[0]!=f.width*4||
       f.offsets[0]||f.modifier[0]||f.pixel_format!=DRM_FORMAT_RGBX8888)return 6;
    struct drm_prime_handle h={.handle=f.handles[0],.flags=DRM_CLOEXEC};
    CHECK(ioctl(dev,DRM_IOCTL_PRIME_HANDLE_TO_FD,&h));
    struct drm_gem_close c={.handle=f.handles[0]};
    CHECK(ioctl(dev,DRM_IOCTL_GEM_CLOSE,&c));
    size_t len=f.pitches[0]*2400;
    struct mapping *m=lookup(h.fd,len);
    uint32_t *px=m->px;
    h.fd=m->fd;
    struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START};
    CHECK(ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync));
    uint64_t hash[3]={0};
    for(unsigned k=0;k<3;k++){
        for(unsigned j=0;j<31;j++){
            unsigned y=360+560*k+j*17;
            for(unsigned x=120;x<960;x+=59)
                hash[k]=(hash[k]^px[y*f.width+x])*1099511628211ULL;
        }
    }
    long long sampled=now();
    unsigned after=plane(dev);
    int last=count();
    long long dt=now()-t;
    sync.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
    CHECK(ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync));

    printf("READ %lld %d %u %u %d %lld %lld %llu %016llx %016llx %016llx\n",t,value,id,after,last,dt,sampled,(unsigned long long)m->inode,
        (unsigned long long)hash[0],(unsigned long long)hash[1],(unsigned long long)hash[2]);
 }
 printf("END %lld %d\n",now(),count());
 printf("mappings=%u\n",used);
 for(unsigned i=0;i<used;i++){
    CHECK(munmap(maps[i].px,maps[i].size));
    close(maps[i].fd);
 }
 close(dev);
}
