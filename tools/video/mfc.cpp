#include <cstdio>
#include <cinttypes>
#include "panther_mfc.h"

static int decode(bool resume, unsigned start)
{

    std::unique_ptr<FILE, decltype(&fclose)> stream(fopen("stream", "rb"), fclose);
    std::unique_ptr<FILE, decltype(&fclose)> sizes(fopen("sizes", "r"), fclose);
    if (!stream || !sizes) return 1;
    PantherMfc mfc;
    int rc = mfc.init(1920, 1080);
    if (rc) { printf("init %d\n", rc); return 1; }
    std::vector<uint8_t> data(4*1024*1024);
    unsigned sent = start, frames = start, n = 0;
    int64_t pts = 0;
    for (unsigned i = 0; i < start; ++i) {
        unsigned skip;
        if (fscanf(sizes.get(), "%u %" SCNd64, &skip, &pts) != 2 ||
            fseek(stream.get(), skip, SEEK_CUR)) return 2;
    }
    while (true) {
        bool wait = true;
        if (sent <= 720) {
            if (sent < 720 && !n) {
                if (fscanf(sizes.get(), "%u", &n) != 1 ||
                    (resume && fscanf(sizes.get(), "%" SCNd64, &pts) != 1) || !n || n > data.size() ||
                    fread(data.data(), 1, n, stream.get()) != n) return 2;
            }
            rc = mfc.send(data.data(), n, resume ? pts : sent);
            if (!rc) { ++sent; n = 0; wait = false; }
            else if (rc != -EAGAIN) { printf("send %u rc=%d\n",sent,rc); return 3; }
        }
        rc = mfc.receive([&](unsigned w, unsigned h, uint8_t *y, unsigned ys,
                             uint8_t *uv, unsigned us, int64_t timestamp) {
            if (w != 1920 || h != 1080) return -EINVAL;
            if (resume) printf("stamp %u %" PRId64 " %" PRId64 "\n", frames, timestamp, mfc.verifiedCookie);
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
        if (resume && !start && frames == 377) {
            printf("interrupt sent=%u received=%u\n", sent, frames);
            return 0;
        }
        if (rc == -EPIPE && sent == 721) break;
        if (rc && rc != -EAGAIN) { printf("receive %u rc=%d\n",frames,rc); return 4; }
        if (wait && rc == -EAGAIN) usleep(1000);
    }
    printf("decoded %u\n", frames - start);
    return frames == 720 && fgetc(stream.get()) == EOF ? 0 : 5;
}

int main(int argc, char **argv)
{
    alarm(60);
    const bool resume = argc == 2 && !strcmp(argv[1], "resume");
    int rc = decode(resume, 0);
    if (rc || !resume) return rc;
    puts("reopen 360");
    return decode(true, 360);
}
