// Linux host test. Use anonymous file descriptors instead of video devices.
#include <cassert>
#include <cerrno>
#include <fcntl.h>
#include <linux/dma-heap.h>
#include <linux/videodev2.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <vector>
#include <algorithm>
#include <memory>

static int testOpen(const char *, int) { return open("/dev/zero", O_RDWR); }
static int state, stops, frees, starts;
static bool ready;
static int testIoctl(int, unsigned long cmd, void *arg)
{
    const auto dst = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    switch (cmd) {
        case DMA_HEAP_IOCTL_ALLOC:
            static_cast<dma_heap_allocation_data *>(arg)->fd = testOpen("", 0);
            break;
        case VIDIOC_G_FMT: {
            auto &pix = static_cast<v4l2_format *>(arg)->fmt.pix_mp;
            pix.pixelformat = V4L2_PIX_FMT_NV12M;
            pix.num_planes = 2;
            pix.width = starts ? 1280 : 896;
            pix.height = pix.width / 2;
            for (int i = 0; i < 2; ++i) {
                pix.plane_fmt[i].bytesperline = pix.width;
                pix.plane_fmt[i].sizeimage = (pix.width * pix.height) >> i;
            }
            break;
        }
        case VIDIOC_G_CROP: {
            auto &crop = static_cast<v4l2_crop *>(arg)->c;
            crop.width = starts ? 1280 : 896;
            crop.height = crop.width / 2;
            break;
        }
        case VIDIOC_G_CTRL: {
            auto *ctrl = static_cast<v4l2_control *>(arg);
            if (ctrl->id == V4L2_CID_MIN_BUFFERS_FOR_CAPTURE) ctrl->value = 2;
            else {
                assert(ctrl->id == 0x0099200d);
                ctrl->value = state;
            }
            break;
        }
        case VIDIOC_STREAMOFF:
            if (*static_cast<unsigned *>(arg) == dst) ++stops;
            else assert(ready);
            break;
        case VIDIOC_STREAMON:
            if (*static_cast<unsigned *>(arg) == dst) ++starts;
            break;
        case VIDIOC_REQBUFS: {
            auto *req = static_cast<v4l2_requestbuffers *>(arg);
            if (!req->count) {
                assert(req->type == dst && stops == 1);
                ++frees;
            }
            break;
        }
        case VIDIOC_DQBUF: {
            auto *b = static_cast<v4l2_buffer *>(arg);
            assert(b->type == dst);
            if (ready) {
                b->timestamp.tv_usec = 1;
                b->m.planes[0].bytesused = 1280 * 640;
                b->m.planes[1].bytesused = 1280 * 320;
            }
            break;
        }
        case VIDIOC_S_FMT: case VIDIOC_QBUF: break;
        default: assert(false);
    }
    return 0;
}

#define ioctl testIoctl
#define open testOpen
#include "../ports/phone/fcodec/panther_mfc.h"
#undef open
#undef ioctl

int main()
{
    PantherMfc codec;
    assert(codec.init(896, 448) == 0);
    const uint8_t au[] = {0, 0, 1, 5};
    assert(codec.send(au, sizeof(au), 98765) == 0);
    int frames = 0;
    auto consume = [&](unsigned w, unsigned h, auto, auto, auto, auto, int64_t pts) {
        assert(w == 1280 && h == 640 && pts == 98765);
        ++frames;
        return 0;
    };
    assert(codec.receive(consume) == -EIO && !stops);
    state = 1;
    assert(codec.receive(consume) == -EAGAIN);
    assert(stops == 1 && frees == 1 && starts == 2 && !frames);
    ready = true;
    assert(codec.receive(consume) == 0 && frames == 1);
}
