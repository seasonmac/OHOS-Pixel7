#include "fcodec.h"
#include <cinttypes>
#include <queue>
#include <dlfcn.h>
#include <unistd.h>

using namespace OHOS;
using namespace OHOS::MediaAVCodec;
using namespace OHOS::MediaAVCodec::Codec;
using Tag = OHOS::Media::Tag;
#define CHECK(expr) do { if (!(expr)) { printf("fail %d %s\n", __LINE__, #expr); _exit(1); } } while (0)
#ifdef CHECK_CODEC_SELECTION
#include "fcodec_selection.h"
#endif
struct Consumer : IBufferConsumerListener { void OnBufferAvailable() override {} };
struct Event {
    bool output;
    uint32_t index;
    std::shared_ptr<Media::AVBuffer> buffer;
};
struct Listener final : MediaCodecCallback {
    std::mutex lock;
    std::condition_variable cv;
    std::queue<Event> queue;
    void OnError(AVCodecErrorType, int32_t code) override { printf("error %d\n", code); _exit(2); }
    void OnOutputFormatChanged(const Format &) override { puts("format"); }
    void push(Event e) {
        std::lock_guard<std::mutex> guard(lock);
        queue.push(e);
        cv.notify_one();
    }
    void OnInputBufferAvailable(uint32_t i, std::shared_ptr<Media::AVBuffer> b) override { push({false,i,b}); }
    void OnOutputBufferAvailable(uint32_t i, std::shared_ptr<Media::AVBuffer> b) override { push({true,i,b}); }
    Event next() {
        std::unique_lock<std::mutex> guard(lock);
        CHECK(cv.wait_for(guard, std::chrono::seconds(5), [&]{return !queue.empty();}));
        auto e = queue.front();
        queue.pop();
        return e;
    }
};
int main(int argc, char **argv)
{
    alarm(60);
    setbuf(stdout, nullptr);
    CHECK(argc == 2 || argc == 3);
    std::string mode = argc == 3 ? argv[2] : "buffer";
    bool surface = mode != "buffer";
    bool avc = mode == "avc";
    bool seek = mode == "seek";
#ifdef CHECK_CODEC_SELECTION
    const bool baseline = mode == "baseline";
    auto decoder = selectDecoder(argv[1], avc, baseline);
    if (baseline) {
        CHECK(selectDecoder(argv[1], true, true));
        puts("baseline verified");
        return 0;
    }
#else
    auto lib = dlopen(argv[1], RTLD_NOW);
    if (!lib) { puts(dlerror()); return 1; }
    auto caps = reinterpret_cast<int32_t (*)(std::vector<CapabilityData>&)>(dlsym(lib, "GetFCodecCapabilityList"));
    auto create = reinterpret_cast<void (*)(const std::string&, std::shared_ptr<CodecBase>&)>(dlsym(lib, "CreateFCodecByName"));
    std::vector<CapabilityData> list;
    CHECK(caps && create && !caps(list));
    const std::string name = avc ? "OMX.Exynos.AVC.Decoder" : "OMX.Exynos.HEVC.Decoder";
    int count = 0;
    for (auto &c : list) if (c.codecName == name) {
        if (avc) CHECK(c.mimeType == "video/avc" && c.isVendor);
        else CHECK(c.mimeType == "video/hevc" && c.isVendor && c.width.maxVal == 1920 && c.height.maxVal == 1080 &&
              c.frameRate.maxVal == 30 && c.profiles.size() == 1 && c.profiles.front() == HEVC_PROFILE_MAIN);
        ++count;
    }
    CHECK(count == 1);
    puts("capability");
    std::shared_ptr<CodecBase> decoder;
    create(name, decoder);
#endif
    Media::Meta caller;
    CHECK(decoder && !decoder->Init(caller));
    auto cb = std::make_shared<Listener>();
    CHECK(!decoder->SetCallback(cb));
    Format fmt;
    fmt.PutIntValue(Tag::VIDEO_WIDTH, 1920);
    fmt.PutIntValue(Tag::VIDEO_HEIGHT, 1080);
    fmt.PutIntValue(Tag::VIDEO_PIXEL_FORMAT, static_cast<int32_t>(VideoPixelFormat::NV12));
    if (!avc) {
        fmt.PutIntValue(Tag::MEDIA_PROFILE, HEVC_PROFILE_MAIN_10);
        CHECK(decoder->Configure(fmt) != 0);
        puts("main10 rejected");
        fmt.PutIntValue(Tag::MEDIA_PROFILE, HEVC_PROFILE_MAIN);
    }
    CHECK(!decoder->Configure(fmt));
    sptr<Surface> consumer;
    if (surface) {
        consumer = Surface::CreateSurfaceAsConsumer("PantherHevc");
        sptr<IBufferConsumerListener> listener = new Consumer();
        CHECK(consumer && !consumer->RegisterConsumerListener(listener));
        auto producer = consumer->GetProducer();
        CHECK(!decoder->SetOutputSurface(Surface::CreateSurfaceAsProducer(producer)));
        puts("surface");
    }
    FILE *sizes = fopen("sizes", "r"), *stream = fopen("stream", "rb");
    CHECK(sizes && stream);
    CHECK(!decoder->Start());
    puts("started");
    int sent = 0, frames = 0;
    for (;;) {
        auto e = cb->next();
        auto b = e.buffer;
        if (!e.output) {
            if (sent > 720) continue;
            int n = 0;
            if (sent < 720) {
                CHECK(fscanf(sizes, "%d %" SCNd64, &n, &b->pts_) == 2 && n > 0 && n <= b->memory_->GetCapacity());
                CHECK(fread(b->memory_->GetAddr(), 1, n, stream) == static_cast<size_t>(n));
            }
            b->memory_->SetSize(n);
            b->flag_ = n ? AVCODEC_BUFFER_FLAG_NONE : AVCODEC_BUFFER_FLAG_EOS;
            CHECK(!decoder->QueueInputBuffer(e.index));
            ++sent;
        } else {
            if (b->flag_ & AVCODEC_BUFFER_FLAG_EOS) break;
            sptr<SurfaceBuffer> buffer;
            uint8_t *y = nullptr;
            int stride = 1920;
            auto pts = b->pts_;
            if (surface) {
                CHECK(!decoder->RenderOutputBuffer(e.index));
                sptr<SyncFence> fence;
                int64_t ts = 0;
                Rect damage{};
                CHECK(!consumer->AcquireBuffer(buffer, fence, ts, damage));
                CHECK(!fence || !fence->IsValid() || !fence->Wait(1000));
                CHECK(ts == pts);
                stride = buffer->GetStride();
                if (!frames) printf("surface stride=%d size=%u fmt=%d ts=%" PRId64 "\n",
                    stride, buffer->GetSize(), buffer->GetFormat(), ts);
                CHECK(stride == 1920 && buffer->GetFormat() == 24 && buffer->GetSize() >= 1920*1620);
                y = static_cast<uint8_t *>(buffer->GetVirAddr());
            } else {
                y = b->memory_->GetAddr();
                CHECK(b->memory_->GetSize() >= 1920*1080*3/2);
            }
            CHECK(y);
            printf("frame %d %" PRId64 " ", frames++, pts);
            for (int row : {120,420,540,660}) for (int col : {128,688,820,960,1100,1232}) {
                auto uv = y + (1080+row/2)*stride + col;
                printf("%02x%02x%02x", y[row*stride+col], uv[0], uv[1]);
            }
            puts("");
            if (surface) {
                CHECK(!consumer->ReleaseBuffer(buffer, -1));
            } else {
                CHECK(!decoder->ReleaseOutputBuffer(e.index));
            }
            if (seek && frames == 377) {
                CHECK(!decoder->Flush());
                {
                    std::lock_guard<std::mutex> guard(cb->lock);
                    cb->queue = {};
                }
                rewind(sizes);
                rewind(stream);
                for (int i=0; i<360; ++i) {
                    int n;
                    int64_t skip;
                    CHECK(fscanf(sizes, "%d %" SCNd64, &n, &skip) == 2 && n > 0 && !fseek(stream, n, SEEK_CUR));
                }
                printf("flush sent=%d restart=360\n", sent);
                frames = sent = 360;
                seek = false;
                CHECK(!decoder->Start());
            }
        }
    }
    CHECK(sent == 721 && frames == 720);
    CHECK(!decoder->Stop());
    CHECK(!decoder->Release());
    puts("done");
}
