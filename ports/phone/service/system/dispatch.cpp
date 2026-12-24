// Explicit single-session manifests or the device owner's OHBili B-only profile.
#include "timeline.h"
#include "eos.h"
#include "translated_audio.h"
#include "ticket.h"
#include "../qwen/qwen.h"
#include "../video/video_pool.h"
#include "ipc_skeleton.h"
#include "message_parcel.h"
#include "ashmem.h"
#include <cstdio>
#include <cstring>
#include "hilog/log.h"
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <thread>
#include <unistd.h>
using namespace OHOS;
using namespace sa30;
namespace {
constexpr char ticket[]="/data/service/el1/public/sa30/selected";
constexpr char secret[]="/data/service/el1/public/sa30/config.env";
VideoGate g;
struct stat authorization{};
Timeline timeline;
EndOfStream eos;
std::atomic<bool> translationFinished{false};
unsigned wanted;
Pipe* pipeData=nullptr;
std::thread translator,watch;
std::atomic<bool> halt{false};
std::atomic<bool> videoDone{true}, audioDone{true};
bool automatic=false;
int64_t candidateSince=0;
uint64_t generation=0;
int64_t now() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec*1000000+t.tv_nsec/1000;
}
bool bindTicket(int audioPid,unsigned audioTrack) {
    int fd=open(ticket,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0) return false;
    struct stat st{};
    if(fstat(fd,&st) || st.st_uid!=getuid() || (st.st_mode & 077) || !S_ISREG(st.st_mode)) {
        close(fd); return false;
    }
    char mode=0;
    int pid=-1,codec=-1;
    unsigned long long surface=0;
    unsigned track=0,candidates=0;
    FILE* f=fdopen(fd,"r");
    if(!f){close(fd);return false;}
    char line[160]{};
    bool valid=fgets(line,sizeof(line),f) && fgetc(f)==EOF;
    fclose(f);
    if(!valid || audioPid<=0 || !audioTrack) return false;
    automatic=std::strcmp(line,"B AUTO com.wathinst.ohbili 20010038\n")==0;
    timeline=Timeline{};
    eos.reset();
    translationFinished=false;
    timeline.epoch=++generation;
    if(automatic) {
        pid=audioPid; track=audioTrack; mode='B';
    } else {
        int n=sscanf(line,"%c %d %d %llu %u %u",&mode,&pid,&codec,&surface,&track,&candidates);
        if(n!=6 || (mode!='B' && mode!='A' && mode!='C') || audioPid!=pid || audioTrack!=track ||
            !timeline.bind(pid,surface,codec,track,candidates)) return false;
    }
    g={static_cast<uint64_t>(now()),timeline.epoch,surface,codec,pid,false,false,INT64_MIN,mode};
    authorization=st;
    wanted=track;
    candidateSince=0;
    VideoPool::Reset(g.session,g.epoch);
    return true;
}
int input(void*,unsigned char* data,int capacity) {
    if(halt || !pipeData->live) return -2;
    short tmp[1600];
    auto left=eos.remaining(pipeData->input.read.load());
    if(!left) return -1; // session.finish, including the final voice turn
    auto count=pipeData->input.take(tmp,std::min<uint64_t>(left,std::min(capacity/2,1600)));
    if(count) std::memcpy(data,tmp,count*2);
    return int(count*2);
}
int output(void* opaque,const unsigned char* data,int bytes) {
    if(halt || !pipeData->live || bytes%2) return -1;
    auto& skipped=*static_cast<uint64_t*>(opaque);
    const auto before=skipped;
    const bool first=!pipeData->output.write.load();
    int result=deliverAudio(*pipeData,data,bytes,skipped);
    if(!before && skipped) {
        HiLogPrint(LOG_CORE,LOG_WARN,0xd002b30,"SA30","SA30 translated queue full track=%{public}u",wanted);
    }
    if(first && !result && skipped==before) {
        HiLogPrint(LOG_CORE,LOG_INFO,0xd002b30,"SA30","SA30 first translated PCM target=en track=%{public}u",wanted);
    }
    return result;
}
void paced(void*,int64_t sourceMs,int64_t rawMs,int64_t adjustedMs,int final) {
    HiLogPrint(LOG_CORE,LOG_INFO,0xd002b30,"SA30",
        "SA30 tempo track=%{public}u final=%{public}d source_ms=%{public}lld raw_ms=%{public}lld adjusted_ms=%{public}lld",
        wanted,final,(long long)sourceMs,(long long)rawMs,(long long)adjustedMs);
}
void worker() {
    Sa30QwenStats stats{};
    uint64_t skipped=0;
    int rc=sa30_qwen_run_paced(secret,input,output,&skipped,&stats,paced);
    translationFinished=true;
    HiLogPrint(LOG_CORE,LOG_INFO,0xd002b30,"SA30","SA30 WSS rc=%{public}d sent=%{public}lld received=%{public}lld first_ms=%{public}lld skipped_samples=%{public}llu\n",
        rc,(long long)stats.input_bytes,(long long)stats.output_bytes,(long long)stats.first_packet_ms,(unsigned long long)skipped);
    // Keep the same delayed original and video clock after a transport failure.
    while(!halt && pipeData->live) {
        short unused[1600];
        pipeData->input.take(unused,1600);
        usleep(20000);
    }
    audioDone=true;
}
void monitor(){
    unsigned i=0;
    while(!halt && pipeData->live && sameTicket(ticket,authorization)) {
        pipeData->pulse=now();
        if(++i%50==0) HiLogPrint(LOG_CORE,LOG_INFO,0xd002b30,"SA30","SA30 frames=%{public}llu voice=%{public}llu overflow=%{public}u head=%{public}llu\n",
            (unsigned long long)pipeData->frames.load(),(unsigned long long)pipeData->consumed.load(),
            pipeData->overflow.load(),(unsigned long long)pipeData->head.load());
        usleep(20000);
    }
    pipeData->live=0;
    halt=true;
    VideoPool::Reset(0,0);
    videoDone=true;
}
// IPC callbacks are serialized by Service. Never join live WebSocket I/O here.
bool reap() {
    if(!audioDone || !videoDone) return false;
    if(watch.joinable()) watch.join();
    if(translator.joinable()) translator.join();
    if(pipeData) munmap(pipeData,sizeof(Pipe));
    pipeData=nullptr;
    g=VideoGate{};
    halt=false;
    return true;
}
bool selectVideo(MessageParcel& data) {
    auto cursor=data.GetReadPosition();
    int32_t pid=-1,codec=-1;
    uint64_t sid=0,session=0,epoch=0;
    if(!data.ReadInt32(pid) || !data.ReadInt32(codec) || !data.ReadUint64(sid) ||
        !data.ReadUint64(session) || !data.ReadUint64(epoch) || data.GetReadableBytes() ||
        pid!=g.pid || codec<0 || !sid || session || epoch || !data.RewindRead(cursor)) return false;
    // In the switch-b build only a fresh direct Surface submission can query.
    // Before binding, restart the stability window without rebuilding the pipe.
    if(!candidateSince || (!timeline.bound && (g.sid!=sid || g.codecId!=codec))) {
        g.sid=sid; g.codecId=codec; candidateSince=now();
        return false;
    }
    if(g.sid!=sid || g.codecId!=codec) {
        halt=true;
        return false;
    }
    if(now()-candidateSince<200000 || pipeData->state!=1) return false;
    if(!timeline.bound) {
        if(!timeline.bind(pid,sid,codec,wanted,1)) return false;
        HiLogPrint(LOG_CORE,LOG_INFO,0xd002b30,"SA30","SA30 auto B epoch=%{public}llu pid=%{public}d codec=%{public}d track=%{public}u",
            (unsigned long long)g.epoch,pid,codec,wanted);
    }
    return true;
}
}
int Sa30Dispatch(uint32_t code, MessageParcel& data, MessageParcel& reply) {
    auto uid=IPCSkeleton::GetCallingUid();
    if(uid==1013 && code==VideoPool::RETURN) return VideoPool::Handle(code,data,reply,g);
    if(uid==1041 && code==1) {
        int32_t pid=-1;
        uint32_t track=0;
        if(!data.ReadInt32(pid) || !data.ReadUint32(track) || data.GetReadableBytes() ||
            !reap() || !bindTicket(pid,track)) return -1;
        int fd=AshmemCreate("sa30",sizeof(Pipe));
        if(fd<0) return -1;
        void* mem=mmap(nullptr,sizeof(Pipe),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if(mem==MAP_FAILED || !reply.WriteInt32(1) || !reply.WriteFileDescriptor(fd)) {
            if(mem!=MAP_FAILED) munmap(mem,sizeof(Pipe));
            close(fd);return -1;
        }
        close(fd);
        pipeData=new(mem) Pipe{};
        pipeData->pulse=now();
        pipeData->live=1;
        videoDone=false;
        watch=std::thread(monitor);
        return 0;
    }
    if(uid!=1013 || halt || !pipeData || !pipeData->live) return -1;
    if(automatic && code==VideoPool::QUERY && !selectVideo(data)) return -1;
    if(!timeline.bound) return -1;
    g.enabled=true;
    g.paused=pipeData->state==2;
    int64_t start=VideoPool::FirstPts();
    if(start!=INT64_MIN && !timeline.running) {
        timeline.start(now(),start);
        audioDone=false;
        pipeData->live=2;
        translator=std::thread(worker);
    }
    if(g.paused) timeline.pause(now()); else timeline.play(now());
    const auto clock=now();
    g.presentedUs=timeline.due(clock);
    // Delay the app's actual render decisions, preserving PTS in the Surface buffer.
    if(automatic && g.mode=='B') {
        g.captureUs=timeline.capture(clock);
#ifdef SA30_ALIGN_PCM
        g.presentedUs=timeline.automaticDue(g.captureUs,pipeData->frames.load()!=0);
#else
        g.presentedUs=g.captureUs-3000000;
#endif
    }
    if(code==VideoPool::DRAIN) {
        int32_t pid,codec;
        uint64_t sid,session,epoch,offered,submitted;
        if(g.mode!='B' || !timeline.running ||
           !data.ReadInt32(pid) || !data.ReadInt32(codec) || !data.ReadUint64(sid) ||
           !data.ReadUint64(session) || !data.ReadUint64(epoch) ||
           !data.ReadUint64(offered) || !data.ReadUint64(submitted) || data.GetReadableBytes() ||
           pid!=g.pid || codec!=g.codecId || sid!=g.sid || session!=g.session || epoch!=g.epoch) return -1;
        if(g.paused) return reply.WriteInt32(-EINPROGRESS) ? 0 : -1;
        eos.seal(*pipeData);
        timeline.inputEnd=true;
        bool ready=eos.ready(*pipeData,offered && offered==submitted,translationFinished.load());
        if(ready && timeline.end(epoch,true,true)) {
            HiLogPrint(LOG_CORE,LOG_INFO,0xd002b30,"SA30",
                "SA30 drain done codec=%{public}d token=%{public}llu pcm=%{public}llu target=%{public}llu "
                "voice=%{public}llu written=%{public}llu",codec,(unsigned long long)submitted,
                (unsigned long long)pipeData->frames.load(),(unsigned long long)eos.pcmEnd,
                (unsigned long long)pipeData->output.read.load(),(unsigned long long)pipeData->output.write.load());
        }
        return reply.WriteInt32(timeline.completed ? 0 : -EAGAIN) ? 0 : -1;
    }
    int rc=VideoPool::Handle(code,data,reply,g);
    if(code==VideoPool::CANCEL && rc==0 && reply.GetDataSize()==sizeof(int32_t)) {
        int32_t status=-1;
        if(reply.ReadInt32(status) && status==0) halt=true;
        reply.RewindRead(0);
    }
    return rc;
}
void Sa30Shutdown() {
    halt=true;
    if(watch.joinable()) watch.join();
    if(translator.joinable()) translator.join();
    if(pipeData) munmap(pipeData,sizeof(Pipe));
    VideoPool::Reset(0,0);
}
