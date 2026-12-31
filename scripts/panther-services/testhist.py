"""Run with patched plugin_interface.cpp as the argument."""
import pathlib,sys,subprocess,tempfile
P=pathlib.Path
s=P(sys.argv[1]).read_text()
code="""
#include <thread>
#include <atomic>
#include <cassert>
#include <cerrno>
#include <string>
#include <vector>
#define HISTOGRAM_UNLIKELY(x) (x)
struct IHistogramPlugin {};
IHistogramPlugin stub;
std::atomic<int> probes{},loads{},calls{},threads{};
int fail=ENOENT;
std::string HISTOGRAM_PLUGIN_SO_PATH="fake";
int probe(const char*,int){++probes;errno=fail;return fail?-1:0;}
#define access probe
#define F_OK 0
struct PluginManager {
 static PluginManager& GetInstance(){static PluginManager m;return m;}
 std::atomic<IHistogramPlugin*> plugin{nullptr};
 IHistogramPlugin *GetPlugin(){return plugin.load();}
 bool LazyLoadPlugin(){++loads;if(fail)return false;plugin=&stub;return true;}
};
"""+s[s.index('static std::atomic<IHistogramPlugin'):s.index('static std::atomic<bool> g_pluginLoading')]+"""
static std::atomic<bool> g_pluginLoading{false};
"""+s[s.index('inline IHistogramPlugin *LoadPluginSlowPath'):s.index('/*',s.index('}).detach();'))]+"""
void run(){if(StartLoadPluginAsync([](auto *p){assert(p==&stub);++calls;}))++threads;}
void waitDone(){while(g_pluginLoading.load())std::this_thread::yield();}
int main(){
 std::vector<std::thread> v;
 for(int i=0;i<8;i++)v.emplace_back([](){for(int j=0;j<15000;j++)run();});
 for(auto&t:v)t.join();
 waitDone();assert(threads==1&&probes==1&&!loads&&!calls);
 PluginManager::GetInstance().plugin=&stub;run();waitDone();assert(calls==1);
 PluginManager::GetInstance().plugin=nullptr;g_plugin=nullptr;g_defaultPluginMissing=false;
 fail=EACCES;run();waitDone();assert(loads==1&&!g_defaultPluginMissing);
 fail=0;run();waitDone();assert(loads==2&&calls==2&&g_plugin==&stub);
}
"""
with tempfile.TemporaryDirectory() as td:
 f=P(td)/'test.cpp';f.write_text(code)
 subprocess.run(['c++','-std=c++17','-pthread',str(f),'-o',td+'/test'],check=True)
 subprocess.run([td+'/test'],timeout=15,check=True)
 print('PASS: 120000 calls, missing, registration, permission retry and successful load')
