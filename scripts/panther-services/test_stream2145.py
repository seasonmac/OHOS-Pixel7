"""Exercise both patched server methods with a fake concurrency detector."""
from pathlib import Path as P
import tempfile, subprocess as sp,sys,shutil,re
src=P(sys.argv[1])
patch=P(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    d=P(tmp)
    for name in re.findall(r'^--- a/(.+)$',patch.read_text(),re.M):
        (d/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy(src/name,d/name)
    sp.run(['git','apply','--no-index',patch],cwd=d,check=True)
    for file in d.rglob('*.cpp'):
        code=file.read_text()
        name=re.search(r'void (\w+)::UpdateStreamInfo\(\)',code)[1]
        methods='\n'.join(re.search(r'void '+name+r'::'+func+r'\(\).*?\n}',code,re.S)[0] for func in ('UpdateStreamInfo','RemoveStreamInfo'))
        test="""#include <cassert>
struct AudioStreamConcurrencyDetector {
    int hits=0;
    static AudioStreamConcurrencyDetector& GetInstance(){static AudioStreamConcurrencyDetector a;return a;}
    void UpdateWriteTime(int,int){++hits;}
    void RemoveStream(int,int){hits=0;}
};
struct Server {
    int audioCheckFreq_=0, checkCount_=0, processConfig_=1, streamIndex_=2, sessionId_=3;
    void UpdateStreamInfo();
    void RemoveStreamInfo();
};
METHODS
int main(){
    Server s;
    for(int freq=0;freq<=100;++freq){
        s.audioCheckFreq_=freq;
        for(int i=0;i<5000;++i){
            s.UpdateStreamInfo();
            assert(AudioStreamConcurrencyDetector::GetInstance().hits==1+(freq>0 && i>=freq));
        }
        assert(s.checkCount_==freq+1);
        s.RemoveStreamInfo();
        assert(s.checkCount_==0);
    }
}
""".replace('METHODS',methods.replace(name+'::','Server::'))
        sp.run(['clang++','-x','c++','-std=c++17','-fsanitize=undefined','-','-o',d/'test'],input=test,text=True,check=True)
        sp.run([d/'test'],check=True)
        print(name,'PASS')
