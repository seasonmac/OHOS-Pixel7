"""Unit-test the patched class with a controllable fake PowerMgr."""
import pathlib as pl, subprocess as sp,re,tempfile,shutil,sys
P=pl.Path
root=P(sys.argv[1])
patch=P(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory() as tmp:
 d=P(tmp)
 for key in ['include/util/audio_running_lock.h','util/audio_running_lock.cpp']:
  f=P('frameworks/native/hdiadapter_new')/key
  (d/f).parent.mkdir(parents=True,exist_ok=True)
  shutil.copy(root/f,d/f)
 sp.run(['git','apply','--no-index',patch],cwd=d,check=True)
 h,cpp=[next(d.rglob('audio_running_lock.'+s)).read_text() for s in ('h','cpp')]
 code=r'''
#include <memory>
#include <thread>
#include <cassert>
#include <atomic>
#include <vector>
#define FEATURE_POWER_MANAGER
#define AUDIO_INFO_LOG(...)
#define AUDIO_ERR_LOG(...)
#define AUDIO_XCOLLIE_FLAG_LOG 0
constexpr int SUCCESS=0;
struct Trace{template<class...T>Trace(T...){}};
using AudioXCollie=Trace;
using WatchTimeout=Trace;
int attempts=0,lockCalls=0,updates=0,unlocks=0;
namespace PowerMgr {
struct RunningLock{
 int Lock(int ms){assert(ms==-1);++lockCalls;return 0;}
 int UpdateWorkSource(std::vector<int> v){return ++updates==1?-1:0;}
 int UnLock(){++unlocks;return 0;}
};
enum class RunningLockType{RUNNINGLOCK_BACKGROUND_AUDIO};
struct PowerMgrClient{
 static PowerMgrClient GetInstance(){return {};}
 std::shared_ptr<RunningLock> CreateRunningLock(const char*,RunningLockType)=delete;
 template<typename S>std::shared_ptr<RunningLock> CreateRunningLock(S n,RunningLockType){
   assert(n=="audio");return ++attempts==1?nullptr:std::make_shared<RunningLock>();
 }
};
}
''' + re.sub(r'^#include ".*"','',h+'\n'+cpp,flags=re.M)+r'''
int main(){
 OHOS::AudioStandard::AudioRunningLock l("audio");
 assert(l.Lock(-1)!=0);
 int id=45;l.UpdateAppsUid(&id,&id+1);
 for(int i=0;i<500;++i)assert(l.UpdateAppsUidToPowerMgr()!=0);
 assert(attempts==1);
 std::this_thread::sleep_for(std::chrono::milliseconds(550));
 assert(l.UpdateAppsUidToPowerMgr()!=0);
 assert(attempts==2&&lockCalls==1&&updates==1);
 assert(l.UpdateAppsUidToPowerMgr()==0&&updates==2);
 assert(l.UpdateAppsUidToPowerMgr()==0&&updates==2);
 assert(l.UnLock()==0&&unlocks==1);
 assert(l.UnLock()==0&&unlocks==1);
 OHOS::AudioStandard::AudioRunningLock cancelled("audio");attempts=0;assert(cancelled.Lock(-1)!=0);assert(cancelled.UnLock()==0);
 std::this_thread::sleep_for(std::chrono::milliseconds(550));
 assert(cancelled.UpdateAppsUidToPowerMgr()==0&&attempts==1);
}
'''
 (d/'test.cpp').write_text(code)
 sp.run(['c++','-std=c++17','-fsanitize=address,undefined','test.cpp','-o','test'],cwd=d,check=True)
 sp.run(['./test'],cwd=d,check=True)
 print('AudioRunningLock tests passed')
