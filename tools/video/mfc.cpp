#include <cstdio>
#include <cinttypes>
#include "panther_mfc.h"
#include "mp4_input.h"

static int decode(bool resume, unsigned start, Mp4Input *mp4)
{

    std::unique_ptr<FILE, decltype(&fclose)> stream(fopen("stream", "rb"), fclose);
    std::unique_ptr<FILE, decltype(&fclose)> sizes(fopen("sizes", "r"), fclose);
    if (!mp4 && (!stream || !sizes)) return 1;
    PantherMfc mfc;
    int rc = mp4 && mp4->avc ? mfc.init(1920, 1080) : mfc.init(1920, 1080, PantherMfc::Codec::HEVC);
    if (rc) { printf("init %d\n", rc); return 1; }
    if (mp4 && !mp4->configure(mfc, start)) return 6;
    std::vector<uint8_t> data(4*1024*1024);
    unsigned sent = start, frames = start, n = 0;
    int64_t pts = 0;
    bool inputEos = false;
    for (unsigned i = 0; !mp4 && i < start; ++i) {
        unsigned skip;
        if (fscanf(sizes.get(), "%u %" SCNd64, &skip, &pts) != 2 ||
            fseek(stream.get(), skip, SEEK_CUR)) return 2;
    }
    while (true) {
        bool wait = true;
        if (sent <= 720) {
            if (mp4 && !n && !inputEos) {
                if (!mp4->read(data, n, pts) || (n == 0) != (sent == 720)) return 7;
                inputEos = !n;
            } else if (sent < 720 && !n) {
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
    return frames == 720 && (mp4 || fgetc(stream.get()) == EOF) ? 0 : 5;
}

int main(int argc, char **argv)
{
    alarm(60);
    Mp4Input source(argc == 2 && !strcmp(argv[1], "native-avc"));
    auto mp4 = source.avc || (argc == 2 && !strcmp(argv[1], "native")) ? &source : nullptr;
    if (mp4 && !mp4->open()) return 8;
    const bool resume = mp4 || (argc == 2 && !strcmp(argv[1], "resume"));
    int rc = decode(resume, 0, mp4);
    if (rc || !resume) return rc;
    puts("reopen 360");
    return decode(true, 360, mp4);
}
