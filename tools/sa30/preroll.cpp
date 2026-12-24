// Exercise the actual SA30 queue and clock code without registering a service,
// accessing the selected track, recording audio or making network calls.
#include "system/stream.h"
#include "system/eos.h"
#include "system/translated_audio.h"
#include "video/lease_ledger.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <unistd.h>
#ifdef DEVICE_AUDIO
#include <ohaudio/native_audiostreambuilder.h>
#include <ohaudio/native_audiorenderer.h>
#endif

using namespace sa30;
#define REQUIRE(expr) do { if (!(expr)) { std::printf("failure line=%d\n",__LINE__); std::exit(1); } } while (0)

static void cases() {
    for (bool seek : {false,true}) {
        Timeline t;
        REQUIRE(t.bind(1,1,0,1,1));
        if (seek) {
            REQUIRE(t.start(0,10));
            t.pause(100000);
            t.flush();
        }
        t.pause(100000);
        REQUIRE(t.capture(300000)==0);
        REQUIRE(t.start(850000,500));
        REQUIRE(t.capture(850000)==0);
        REQUIRE(!t.start(875000,999) && t.capture(875000)==0);
        t.pause(900000);
        REQUIRE(t.due(5000000)==INT64_MIN);
        t.play(1200000);
        std::printf("seek=%d extra_us=%lld\n",seek,(long long)t.anchor-1200000);
        REQUIRE(t.due(4199999)==INT64_MIN && t.due(4200000)==500);
        t.pause(4300000);
        t.pause(4400000);
        REQUIRE(t.due(4700000)==100500);
        t.play(4900000);
        REQUIRE(t.due(5000000)==200500);
        t.inputEnd=true;
        REQUIRE(!t.end(t.epoch-1,true,true));
        REQUIRE(t.end(t.epoch,true,true));
        REQUIRE(t.due(5000001)==INT64_MIN && !t.start(5000001,0));
    }
    Timeline t;
    REQUIRE(t.bind(1,1,0,1,1));
    REQUIRE(t.automaticDue(0,false)==-3000000);
    t.pause(0);
    t.play(100000);
    REQUIRE(t.start(200000,100) && t.due(3200000)==100);
    REQUIRE(t.automaticDue(25000,false)==-2975000);
    REQUIRE(t.automaticDue(60000,true)==-3000000);
    REQUIRE(t.automaticDue(3059999,true)==-1);
    REQUIRE(t.automaticDue(3060000,true)==0);
    t.flush();
    REQUIRE(t.start(5000000,200));
    REQUIRE(t.automaticDue(100001,false)==-2899999);
    REQUIRE(t.automaticDue(3000000,true)==0);

    // At 60 fps under pressure, OFFER must not evict the first frame
    // while the second is still waiting for the adjusted deadline.
    VideoPool::Ledger<int> queue;
    VideoPool::Key k{1,0,1,1,1};
    queue.reset(k.session,k.epoch);
    for (unsigned i=0;i<=183;++i) {
        const int64_t capture=i*1000000LL/60;
        REQUIRE(queue.offer(k,i+1,capture,i+1,i+1,4,0,capture,4*181,capture-3060000));
    }
    REQUIRE(!queue.poll(k,-1,false));
    auto first=queue.poll(k,0,false);
    REQUIRE(first && first->token==1 && queue.finish(k,first->lease));
}

#ifdef DEVICE_AUDIO
static Pipe channel;
static Stream stream;
static unsigned rate;
static std::atomic<int64_t> firstFill{0};
static int64_t now() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC,&t);
    return int64_t(t.tv_sec)*1000000+t.tv_nsec/1000;
}
static OH_AudioData_Callback_Result fill(OH_AudioRenderer*,void*,void *ptr,int32_t bytes) {
    if (!ptr || bytes<=0 || bytes%4) return AUDIO_DATA_CALLBACK_RESULT_INVALID;
    std::memset(ptr,0,bytes);
    auto *pcm=static_cast<short*>(ptr);
    unsigned frames=bytes/4;
    const uint64_t base=channel.frames.load();
    if (!base) firstFill=now();
    const unsigned media=base>=rate ? 0 : std::min<unsigned>(frames,rate-base);
    if (media) stream.process(channel,rate,pcm,media);
    if (frames>media) stream.process(channel,rate,pcm+media*2,frames-media,true);
    return AUDIO_DATA_CALLBACK_RESULT_VALID;
}
static int run(unsigned delay) {
    OH_AudioStreamBuilder *b=nullptr;
    OH_AudioRenderer *r=nullptr;
    REQUIRE(!OH_AudioStreamBuilder_Create(&b,AUDIOSTREAM_TYPE_RENDERER));
    REQUIRE(!OH_AudioStreamBuilder_SetSamplingRate(b,rate));
    REQUIRE(!OH_AudioStreamBuilder_SetChannelCount(b,2));
    REQUIRE(!OH_AudioStreamBuilder_SetSampleFormat(b,AUDIOSTREAM_SAMPLE_S16LE));
    REQUIRE(!OH_AudioStreamBuilder_SetRendererInfo(b,AUDIOSTREAM_USAGE_MUSIC));
    REQUIRE(!OH_AudioStreamBuilder_SetRendererWriteDataCallback(b,fill,nullptr));
    REQUIRE(!OH_AudioStreamBuilder_GenerateRenderer(b,&r));
    Timeline t;
    VideoPool::Ledger<int> video, aligned;
    VideoPool::Key key{1,0,1,1,t.epoch};
    video.reset(key.session,key.epoch);
    aligned.reset(key.session,key.epoch);
    REQUIRE(t.bind(1,1,0,1,1));
    t.pause(now());
    usleep(delay);
    REQUIRE(video.offer(key,1,500,1,1,4,0,0));
    REQUIRE(aligned.offer(key,1,500,1,1,4,0,0));
    REQUIRE(t.start(now(),500));
    t.pause(now());
    const int64_t frozen=t.capture(now());
    usleep(150000);
    channel.rate=rate;
    channel.live=2;
    int64_t resume=now();
    t.play(resume);
    REQUIRE(!OH_AudioRenderer_Start(r));
    const auto started=now();
    EndOfStream eos;
    uint64_t skipped=0;
    bool queued=false, finished=false;
    int64_t audio=-1, due=-1, alignedDue=-1;
    int64_t lastPos=-1, lastStamp=-1, interpolated=-1;
    int64_t nextSample=2500000;
    unsigned regressions=0, points=0;
    while (now()-resume < 6000000) {
        auto elapsed=now()-resume;
        if (!queued && elapsed>500000) {
            static const unsigned char zeros[48000]={};
            REQUIRE(deliverAudio(channel,zeros,sizeof(zeros),skipped)==0 && !skipped);
            queued=true;
        }
        // Drain locally in place of the network reader.
        short samples[1600];
        auto n=channel.input.take(samples,1600);
        REQUIRE(std::all_of(samples,samples+n,[](short value){return value==0;}));
        if (channel.frames>=rate) eos.seal(channel);
        if (due<0) {
            auto frame=video.poll(key,t.capture(now())-3000000,t.paused);
            if (frame) {
                due=now()-resume;
                REQUIRE(frame->pts==500 && video.finish(key,frame->lease));
            }
        }
        // Compare identical media on the same stream. Do not move the
        // original clock or hide failures of the resume-based gate.
        if (alignedDue<0) {
            const auto deadline=t.automaticDue(t.capture(now()),channel.frames.load()!=0);
            auto frame=aligned.poll(key,deadline,t.paused);
            if (frame) {
                alignedDue=now()-resume;
                REQUIRE(frame->pts==500 && aligned.finish(key,frame->lease));
            }
        }
        if (elapsed>=nextSample && elapsed<3700000) {
            nextSample=elapsed+10000;
            int64_t pos=0,stamp=0;
            REQUIRE(!OH_AudioRenderer_GetTimestamp(r,CLOCK_MONOTONIC,&pos,&stamp));
            const auto target=3LL*rate;
            const auto us=stamp/1000-resume;
            REQUIRE(pos>=0 && us>=0);
            if (pos<lastPos || us<lastStamp) ++regressions;
            if (audio<0 && pos>=target) {
                REQUIRE(lastPos>=0 && lastPos<target && us>lastStamp);
                audio=us-(pos-target)*1000000/rate;
                interpolated=lastStamp+(target-lastPos)*(us-lastStamp)/(pos-lastPos);
            }
            if (pos!=lastPos) ++points;
            lastPos=pos;
            lastStamp=us;
        }
        bool drained=queued && eos.remaining(channel.input.read.load())==0;
        if (eos.ready(channel,due>=0 && alignedDue>=0,drained) && audio>=0) {
            t.inputEnd=true;
            finished=t.end(key.epoch,true,true);
            break;
        }
        usleep(2000);
    }
    uint32_t underruns=0;
    REQUIRE(!OH_AudioRenderer_GetUnderflowCount(r,&underruns));
    REQUIRE(!OH_AudioRenderer_Stop(r));
    REQUIRE(!OH_AudioRenderer_Release(r));
    REQUIRE(!OH_AudioStreamBuilder_Destroy(b));
    REQUIRE(firstFill>=resume && interpolated>=0 && alignedDue>=0 && !aligned.bytesHeld());
    const auto origin=t.pcmOffset;
    std::printf("pcm_offset_us=%lld\n",(long long)origin);
    std::printf("points=%u regressions=%u interpolated=%lld base_delta=%lld "
                "aligned_due=%lld aligned_delta=%lld dispatch_lag=%lld\n",
                points,regressions,(long long)interpolated,(long long)(due-interpolated),
                (long long)alignedDue,(long long)(alignedDue-interpolated),
                (long long)(alignedDue-origin-3000000));
    std::printf("start_us=%lld first_callback_us=%lld audio_origin_us=%lld\n",
                (long long)(started-resume),(long long)(firstFill.load()-resume),
                (long long)(audio-3000000));
    std::printf("rate=%u wait=%u frozen=%lld audio=%lld video=%lld offset=%lld under=%u "
                "input=%llu consumed=%llu complete=%d\n",rate,delay,(long long)frozen,
                (long long)audio,(long long)due,(long long)(due-audio),underruns,
                (unsigned long long)channel.input.write.load(),
                (unsigned long long)channel.consumed.load(),finished);
    REQUIRE(finished && !video.bytesHeld() && channel.input.write==16000 &&
            channel.input.read==16000 && channel.consumed==24000 && !channel.overflow && !underruns);
    REQUIRE(points>=10 && !regressions && alignedDue>=origin+3000000 &&
            alignedDue<origin+3050000 && std::abs(alignedDue-interpolated)<100000);
    return frozen==0 && due>=3000000 && due<3050000 && std::abs(due-audio)<100000 ? 0 : 2;
}
#endif

int main(int argc,char **argv) {
#ifdef DEVICE_AUDIO
    if (argc==3) {
        alarm(12);
        rate=std::atoi(argv[1]);
        REQUIRE(rate==44100 || rate==48000);
        return run(std::atoi(argv[2]));
    }
#else
    (void)argc; (void)argv;
#endif
    cases();
    return 0;
}
