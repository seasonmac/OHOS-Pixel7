#include "timeline.h"
#include "stream.h"
#include "routes.h"
#include <mutex>
#include "iservice_registry.h"
#include "message_parcel.h"
#include "message_option.h"
#include <thread>
#include <sys/mman.h>
#include "ashmem.h"
#include <unistd.h>
#include <time.h>
using namespace OHOS;
using namespace sa30;
namespace {
// A single selected track at a time. No IPC in the renderer's write path.
std::mutex control;
Routes routes;
bool workerRunning=false;
std::atomic<uint64_t> generation{0};
std::atomic<unsigned> event{0};
// Accessed only under busy. A new route cannot write into the old pipe.
uint64_t attached=0, attachedGeneration=0;
std::atomic<Pipe*> active{nullptr};
std::atomic_flag busy=ATOMIC_FLAG_INIT;
Stream stream;
uint64_t Now() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return uint64_t(ts.tv_sec)*1000000+ts.tv_nsec/1000;
}
bool matches(int uid,int pid,unsigned id) {
    return uid==20010038 && pid>0 && id && attached==routeKey(pid,id) &&
        attachedGeneration==generation.load();
}
void connectTrack(uint64_t key,uint64_t epoch) {
    int pid=int(key>>32);
    unsigned id=unsigned(key);
    auto manager=SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    for(int attempt=0;manager && attempt<1200 && epoch==generation;++attempt) {
        auto remote=manager->CheckSystemAbility(65941);
        if(!remote) {usleep(250000); continue;}
        MessageParcel req,rep;
        MessageOption opt;
        if(!req.WriteInterfaceToken(u"ohos.sa30") || !req.WriteInt32(pid) ||
            !req.WriteUint32(id) || remote->SendRequest(1,req,rep,opt)!=0 ||
            rep.ReadInt32()!=1) {usleep(250000); continue;}
        int fd=rep.ReadFileDescriptor();
        if(fd<0) break;
        if(AshmemGetSize(fd)!=int(sizeof(Pipe))){close(fd);break;}
        void* mem=mmap(nullptr,sizeof(Pipe),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        close(fd);
        if(mem==MAP_FAILED) break;
        auto* p=static_cast<Pipe*>(mem);
        while(busy.test_and_set()) usleep(500);
        stream=Stream{};
        p->state=event.load();
        attached=key;
        attachedGeneration=epoch;
        if(epoch==generation) active.store(p);
        busy.clear();
        while(p->live && epoch==generation){
            p->state=event.load();
            uint64_t beat=p->pulse.load();
            if(Now()>beat+500000) break;
            usleep(5000);
        }
        while(busy.test_and_set()) usleep(500);
        active.store(nullptr);
        p->live=0;
        busy.clear();
        munmap(mem,sizeof(Pipe));
        if(epoch!=generation) break;
        usleep(250000);
    }
}
void serveTracks() {
    std::unique_lock<std::mutex> lock(control);
    while(routes.selected) {
        const auto key=routes.selected, epoch=generation.load();
        lock.unlock();
        connectTrack(key,epoch);
        lock.lock();
        if(epoch==generation) break;
    }
    workerRunning=false;
}
}
extern "C" void Sa30AudioEvent(int uid,int pid,unsigned id,int what) {
    if(uid!=20010038 || pid<=0 || !id) return;
    std::lock_guard<std::mutex> lock(control);
    if(routes.update(routeKey(pid,id),what)) ++generation;
    event=!routes.selected ? 0 : routes.paused ? 2 : 1;
    if(routes.selected && !workerRunning) {
        workerRunning=true;
        std::thread(serveTracks).detach();
    }
}
extern "C" void Sa30Pcm(int uid,int pid,unsigned id,int rate,int channels,short* pcm,unsigned frames) {
    if(channels!=2 || event!=1 || busy.test_and_set()) return;
    Pipe* p=active.load();
    if(p && matches(uid,pid,id) && p->live==2 && Now()<=p->pulse.load()+500000 && (!p->rate || p->rate==unsigned(rate))) {
        p->rate=rate;
        stream.process(*p,rate,pcm,frames);
    }
    busy.clear();
}
extern "C" bool Sa30Tail(int uid,int pid,unsigned id,int rate,short* pcm,unsigned frames) {
    if(event!=1 || (pcm==nullptr)!=(frames==0) || (rate!=44100 && rate!=48000) || busy.test_and_set()) return false;
    Pipe* p=active.load();
    bool fill=p && matches(uid,pid,id) && p->live==2 && p->drainRequested &&
        p->state==1 && p->rate==unsigned(rate) && Now()<=p->pulse.load()+500000;
    if(fill && pcm) stream.process(*p,rate,pcm,frames,true);
    busy.clear();
    return fill;
}
extern "C" void Sa30Head(int uid,int pid,unsigned id,uint64_t pos,uint64_t stamp,uint64_t latency){
    if(busy.test_and_set()) return;
    Pipe* p=active.load();
    if(p && matches(uid,pid,id)) { p->head=pos>latency ? pos-latency : 0; p->stamp=stamp; }
    busy.clear();
}
