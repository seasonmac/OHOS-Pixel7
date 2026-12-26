from pathlib import Path
import os,json,subprocess,hashlib
root=Path(os.environ.get('OHOS_ROOT',Path.home()/'github/OHOS-Pixel7-repro/.build/openharmony'))/'out'
tool=root/'panther/clang_x64/developtools/syscap_codec/syscap_tool'
base=Path(os.environ.get('JSVM_BASE','../jsvm01/caps')).resolve()
cap='SystemCapability.Collaboration.RemoteCommunication'
def run(*args):
 subprocess.run([tool,'-P',*args,'-o','.'],check=True)
def decode(src):
 run('-d','-i',src)
 return json.loads(Path('pcid.json').read_text())
pcid=decode(base/'pcid.sc')
assert 'SystemCapability.ArkCompiler.JSVM' in pcid['syscap']['os']
pcid['syscap']['private'].append(cap)
Path('product.json').write_text(json.dumps(pcid))
run('-e','-i','product.json')
assert decode('pcid.sc')==pcid
src=json.loads((base/'syscap.json').read_text())
src['components'].append({'component':'panther_rcp','syscap':[cap]})
Path('syscap.json').write_text(json.dumps(src,indent=2)+'\n')
