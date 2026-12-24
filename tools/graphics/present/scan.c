// Read only the complementary test words on the panther scanout plane.
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static long long now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

#if PANEL_EVENTS
#include "panel_events.h"
static int slot;
#endif

static int decode(int dev, unsigned id) {
    struct drm_mode_fb_cmd2 f = {.fb_id=id};
    if (ioctl(dev, DRM_IOCTL_MODE_GETFB2, &f) || !f.handles[0]) return -1;
    struct drm_gem_close c = {.handle=f.handles[0]};
    struct drm_prime_handle h = {.handle=c.handle, .flags=DRM_CLOEXEC};
    int rc = ioctl(dev, DRM_IOCTL_PRIME_HANDLE_TO_FD, &h);
    ioctl(dev, DRM_IOCTL_GEM_CLOSE, &c);
    if (rc) return -1;
#if PANEL_EVENTS
    slot = buffer_slot(h.fd);
#endif
    int value = -1;
    if ((f.width == 1080 || f.width == 1088) && f.height == 2400 &&
        f.pitches[0] == f.width*4 && !f.offsets[0] && !f.modifier[0] &&
        f.pixel_format == DRM_FORMAT_RGBX8888) {
        size_t n = f.pitches[0]*2400;
        const uint32_t *p = mmap(NULL,n,PROT_READ,MAP_SHARED,h.fd,0);
        if (p != MAP_FAILED) {
            struct dma_buf_sync sync = {.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START};
            if (!ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync)) {
#if IJK_CLOCK
                // Landscape 1920x1080 video centered in a 2400x1080 display.
                int levels[22];
                for (int i=0; i<22; ++i) {
                    unsigned rgb = p[(360 + 80*i)*f.width + 540];
                    int mean = ((rgb & 255) + ((rgb >> 8) & 255) + ((rgb >> 16) & 255))/3;
                    levels[i] = mean < 48 ? 0 : (mean > 207 ? 1 : -1);
                }
                int reverse = levels[0] == 1;
                int valid = levels[0] == reverse && levels[21] == !reverse;
                int code = 0;
                for (int i=1; i<=10; ++i) {
                    int bit = levels[reverse ? 21-i : i];
                    int complement = levels[reverse ? 11-i : i+10];
                    valid &= bit >= 0 && bit + complement == 1;
                    code |= (bit == 1) << (i-1);
                }
                sync.flags = DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
                if (!ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync) && valid && code > 0 && code <= 720)
                    value = code;
#else
                unsigned bits = 0;
                int valid = 1;
                for (int i=0; i<20; i++) {
                    unsigned rgb = p[f.width*1200 + 160 + 40*i] & 0xffffff;
                    if (rgb == 0xffffff) bits |= 1u << i;
                    else if (rgb != 0) valid = 0;
                }
#if SAMPLE_SOAK
                // Verify the four synthetic quadrants as well as the frame code.
                static const unsigned expected[] = {0xff, 0xff00, 0xff0000, 0xffff};
                for (int i=0; i<4; i++) {
                    unsigned rgb = p[(600 + (i/2)*1200)*f.width + 270 + (i%2)*540];
                    if (((rgb ^ expected[i]) & 0xf0f0f0) != 0) valid = 0;
                }
#endif
                sync.flags = DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
                if (!ioctl(h.fd,DMA_BUF_IOCTL_SYNC,&sync) && valid &&
                    ((bits >> 10) ^ (bits & 1023)) == 1023 && (bits & 512))
                    value = bits & 511;
#endif
            }
            munmap((void *)p,n);
        }
    }
    close(h.fd);
    return value;
}

int main(void) {
    int fd = open("/dev/dri/card0", O_RDWR|O_CLOEXEC);
    if (fd < 0) return 1;
#if PANEL_EVENTS
    pthread_t collector;
    if (pthread_create(&collector,NULL,panel_events,NULL)) return 6;
#endif
    unsigned last = 0;
    long long end = now()+10000000, prev = now(), gap = 0;
#if IJK_CLOCK
    end = now()+16500000;
#elif SAMPLE_SOAK
    end = now()+200000;
#endif
    while (now() < end) {
        struct drm_mode_get_plane plane = {.plane_id=48};
        if (ioctl(fd, DRM_IOCTL_MODE_GETPLANE, &plane)) return 2;
        long long t = now();
        if (t-prev > gap) gap = t-prev;
        prev = t;
        if (plane.fb_id && plane.fb_id != last) {
            unsigned id = plane.fb_id;
            int value = decode(fd,id);
            plane.count_format_types = 0;
            if (ioctl(fd, DRM_IOCTL_MODE_GETPLANE, &plane)) return 3;
            if (plane.fb_id != id) continue;
            char buf[32] = {0};
            int count = open("/sys/kernel/debug/dri/0/crtc-0/frame_done_count", O_RDONLY|O_CLOEXEC);
            if (count < 0) return 4;
#if PANEL_EVENTS
            long long beforeCount = now();
#endif
            if (read(count,buf,sizeof(buf)-1) <= 0) return 5;
#if PANEL_EVENTS
            long long afterCount = now();
#endif
            close(count);
            printf("scan %lld %d %lld %lld %lu\n", t, value, gap, now()-t, strtoul(buf,NULL,10));
#if PANEL_EVENTS
            printf("buffer %lld %d %lld %lld\n",t,slot,beforeCount,afterCount);
#endif
            gap = 0;
            last = id;
#if !SAMPLE_SOAK && !IJK_CLOCK
            if (value == 480) break;
#endif
        }
        usleep(1000);
    }
#if PANEL_EVENTS
    if (pthread_join(collector,NULL)) return 7;
#endif
    close(fd);
    return 0;
}
