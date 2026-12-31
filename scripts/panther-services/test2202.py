"""Compare patched history logic to upstream and check connection routing with stubs."""
import tempfile,sys,shutil,re,subprocess as sp
from pathlib import Path as P
root=P(sys.argv[1])
with tempfile.TemporaryDirectory() as t:
 d=P(t)
 for path in sys.argv[2:]:
  patch=P(path).resolve()
  for f in re.findall(r'^--- a/(.*)$',patch.read_text(),re.M):
   (d/f).parent.mkdir(parents=True,exist_ok=True)
   shutil.copy(root/f,d/f)
  sp.run(['git','apply','--no-index',patch],cwd=d,check=True)
 def extract(base,name,pattern):
  s=next(base.rglob(name+'.cpp')).read_text()
  return re.search(pattern+r'.*?\n}',s,re.S)[0]
 def hist(base):
  return extract(base,'rs_dirty_region_manager',r'RectI RSDirtyRegionManager::MergeHistory\(')
 hub=extract(d,'rs_render_service_connect_hub',r'sptr<RSIClientToRenderConnection> RSRenderServiceConnectHub::GetClientToRenderConnection\(')
 code=r"""
#include <algorithm>
#include <random>
#include <cassert>
#include <cstdint>
using namespace std;
struct RectI {
 int left_,top_,width_,height_;
 int GetRight()const{return left_+width_;}
 int GetBottom()const{return top_+height_;}
 bool IsEmpty()const{return width_<=0||height_<=0;}
 RectI JoinRect(RectI b)const{
    if(b.IsEmpty())return *this;
    if(IsEmpty())return b;
    int l=min(left_,b.left_),t=min(top_,b.top_);
    return {l,t,max(GetRight(),b.GetRight())-l,max(GetBottom(),b.GetBottom())-t};
 }
 bool operator==(const RectI&)const=default;
};
struct RSDirtyRegionManager {
 RectI surfaceRect_{},dirtyHistory_[10]{};
 unsigned historySize_=0,historyHead_=9;
 RectI GetHistory(unsigned i)const{return dirtyHistory_[(i+historyHead_)%historySize_];}
 RectI Original(unsigned,RectI)const;
 RectI MergeHistory(unsigned,RectI)const;
};
OLD
NEW
#define ROSEN_LOGE(...)
#define ROSEN_LOGI(...)
template<class T> using sptr=T*;
struct RSIClientToRenderConnection{};
bool uni=true;
struct RSSystemProperties{static bool GetUniRenderEnabled(){return uni;}};
constexpr uint64_t INVALID_TOKEN_MASK_ID=0;
struct RSRenderServiceConnectHub{
 int lookups=0,reconnect=0;
 RSIClientToRenderConnection normal,custom;
 static RSRenderServiceConnectHub* GetInstance(){static RSRenderServiceConnectHub h;return &h;}
 auto GetRenderServiceConnection(){++reconnect;return make_pair(nullptr,&normal);}
 static auto GetRenderService(){return GetInstance()->GetRenderServiceConnection();}
 auto FindClientToRenderConnection(uint64_t id){++lookups;return id==1?&custom:nullptr;}
 static sptr<RSIClientToRenderConnection> GetClientToRenderConnection(uint64_t);
};
HUB
int main(int argc,char**){
 uni=argc==1;
 auto h=RSRenderServiceConnectHub::GetInstance();
 for(int i=0;i<5000;i++)assert(h->GetClientToRenderConnection(0)==&h->normal);
 assert(h->lookups==0);
 assert(h->GetClientToRenderConnection(1)==(uni?&h->custom:&h->normal));
 assert(h->GetClientToRenderConnection(2)==&h->normal);
 assert(h->lookups==(uni?2:0));
 mt19937 rng(42);
 auto rect=[&](){return RectI{int(rng()%300)-100,int(rng()%300)-100,int(rng()%99),int(rng()%99)};};
 RSDirtyRegionManager m;
 for(int i=0;i<20000;i++){
   if(i%31==0)m=RSDirtyRegionManager{};
   m.surfaceRect_=i%3?RectI{0,0,1080,2400}:rect();
   RectI r=rect();
   m.historyHead_=(m.historyHead_+1)%10;
   m.dirtyHistory_[m.historyHead_]=r;
   m.historySize_=min(10u,m.historySize_+1);
   for(unsigned a=0;a<=12;a++)assert(m.Original(a,r)==m.MergeHistory(a,r));
 }
}
""".replace('OLD',hist(root).replace('::MergeHistory','::Original')).replace('NEW',hist(d)).replace('HUB',hub)
 sp.run(['clang++','-x','c++','-std=c++20','-fsanitize=undefined','-','-o',d/'test'],input=code,text=True,check=True)
 for args in [[],['legacy']]:sp.run([d/'test',*args],check=True)
 print('PASS: 260000 history comparisons, default / custom / missing token, both render modes')
