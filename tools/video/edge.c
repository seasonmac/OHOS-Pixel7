// Read only aggregate edge coverage on panther's RGBX scanout plane.
// The silent test clip has a 24-source-pixel white frame on all four sides.
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <stdint.h>

#define CHECK(x) do { if ((x) < 0) { perror(#x); return 1; } } while (0)
static int white(uint32_t p) {
  return (p&255)>205 && ((p>>8)&255)>205 && ((p>>16)&255)>205 && ((p>>24)&255)>205;
}

int main(void) {
  int dev=open("/dev/dri/card0",O_RDWR|O_CLOEXEC);
  CHECK(dev);
  struct drm_mode_get_plane plane={.plane_id=48};
  CHECK(ioctl(dev, DRM_IOCTL_MODE_GETPLANE, &plane));
  struct drm_mode_fb_cmd2 f={.fb_id=plane.fb_id};
  CHECK(ioctl(dev, DRM_IOCTL_MODE_GETFB2, &f));
  if (!f.handles[0] || (f.width!=1080 && f.width!=1088) || f.height!=2400 ||
      f.pitches[0]!=f.width*4 || f.offsets[0] || f.modifier[0] ||
      f.pixel_format!=DRM_FORMAT_RGBX8888) return 2;
  struct drm_prime_handle h={.handle=f.handles[0], .flags=DRM_CLOEXEC};
  CHECK(ioctl(dev,DRM_IOCTL_PRIME_HANDLE_TO_FD,&h));
  struct drm_gem_close c={.handle=f.handles[0]};
  CHECK(ioctl(dev,DRM_IOCTL_GEM_CLOSE,&c));
  size_t size=f.pitches[0]*2400;
  const uint32_t *px=mmap(NULL,size,PROT_READ,MAP_SHARED,h.fd,0);
  if (px==MAP_FAILED) return 3;
  struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START};
  CHECK(ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync));
#ifdef CHECK_PHASE
  unsigned sums[4]={0};
  for (int i=0;i<800;i++) {
    uint32_t p=px[(800+i)*f.width+108];
    for(int j=0;j<4;j++) sums[j]+=(p>>(8*j))&255;
  }
#endif
  int edge[4]={0}, black=0;
  for(int i=0;i<800;i++){
    int x=140+i,y=800+i;
    edge[0]+=white(px[y*f.width+12]);
    edge[1]+=white(px[y*f.width+1067]);
    edge[2]+=white(px[252*f.width+x]);
    edge[3]+=white(px[2147*f.width+x]);
    black+=((px[120*f.width+x]&0xffffff)==0 && (px[2280*f.width+x]&0xffffff)==0);
  }
  sync.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
  plane.count_format_types=0;
  CHECK(ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync));
  CHECK(ioctl(dev, DRM_IOCTL_MODE_GETPLANE, &plane));
  if (plane.fb_id != f.fb_id) return 4;
#ifdef CHECK_PHASE
  printf("bytes=%u,%u,%u,%u\n",sums[0]/800,sums[1]/800,sums[2]/800,sums[3]/800);
#endif
  printf("edges=%d,%d,%d,%d bars=%d n=800\n",edge[0],edge[1],edge[2],edge[3],black);
  munmap((void *)px,size);
  close(h.fd);
  close(dev);
  return 0;
}
