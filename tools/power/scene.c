// One aggregate measurement of the disposable foreground HAP.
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
#include <time.h>
#include "scene_model.h"

static long long micros(clockid_t id) {
  struct timespec t;
  clock_gettime(id,&t);
  return t.tv_sec*1000000LL+t.tv_nsec/1000;
}

int main(void) {
  int panel = 0;
  FILE *fp=fopen("/sys/class/backlight/panel0-backlight/actual_brightness","r");
  if (!fp || fscanf(fp,"%d",&panel)!=1) return 5;
  fclose(fp);
  const double *lut = panel==2521 ? LEVEL_2521 : panel==418 ? LEVEL_418 :
                      panel==96 ? LEVEL_96 : NULL;
  if (!lut) return 6;
  long long start=micros(CLOCK_MONOTONIC);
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
  long long stamp=micros(CLOCK_REALTIME);
  double mean;
  double bias=leakage(px+108*f.width,f.width,lut,&mean);
  sync.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
  plane.count_format_types=0;
  CHECK(ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync));
  CHECK(ioctl(dev, DRM_IOCTL_MODE_GETPLANE, &plane));
  if (plane.fb_id != f.fb_id) return 4;
  printf("scene %lld %d %.5f %.5f %lld\n",stamp,panel,bias,mean,micros(CLOCK_MONOTONIC)-start);
  munmap((void *)px,size);
  close(h.fd);
  close(dev);
  return 0;
}
