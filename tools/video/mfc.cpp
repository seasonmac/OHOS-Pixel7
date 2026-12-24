#include <cstdio>
#include "panther_mfc.h"

// Fixed silent 1080p test fixture. Decode order indices are not presentation times.
int main()
{
    alarm(60);
    auto stream = fopen("stream", "rb");
    auto sizes = fopen("sizes", "r");
    if (!stream || !sizes) return 1;
    PantherMfc mfc;
    int rc = mfc.init(1920, 1080);
    if (rc) { printf("init %d\n", rc); return 1; }
    std::vector<uint8_t> data(4*1024*1024);
    unsigned sent = 0, frames = 0, n = 0;
    while (true) {
        bool wait = true;
        if (sent <= 720) {
            if (sent < 720 && !n) {
                if (fscanf(sizes, "%u", &n) != 1 || !n || n > data.size() ||
                    fread(data.data(), 1, n, stream) != n) return 2;
            }
            rc = mfc.send(data.data(), n, sent);
            if (!rc) { ++sent; n = 0; wait = false; }
            else if (rc != -EAGAIN) { printf("send %u rc=%d\n",sent,rc); return 3; }
        }
        rc = mfc.receive([&](unsigned w, unsigned h, uint8_t *y, unsigned ys,
                             uint8_t *uv, unsigned us, int64_t) {
            if (w != 1920 || h != 1080) return -EINVAL;
            printf("frame %u ", frames++);
            for (unsigned row : {120, 420, 540, 660}) {
                for (unsigned col : {128, 688, 820, 960, 1100, 1232}) {
                    auto pair = uv + row/2*us + col;
                    printf("%02x%02x%02x", y[row*ys+col], pair[0], pair[1]);
                }
            }
            puts("");
            return 0;
        });
        if (rc == -EPIPE && sent == 721) break;
        if (rc && rc != -EAGAIN) { printf("receive %u rc=%d\n",frames,rc); return 4; }
        if (wait && rc == -EAGAIN) usleep(1000);
    }
    printf("decoded %u\n", frames);
    return frames == 720 && fgetc(stream) == EOF ? 0 : 5;
}
