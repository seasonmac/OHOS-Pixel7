import json, subprocess, os
from pathlib import Path
root=Path(os.environ.get("OHOS_ROOT",Path.home()/"github/OHOS-Pixel7-repro/.build/openharmony"))/"out"
cap='SystemCapability.ArkCompiler.JSVM'
tool=root/'panther/clang_x64/developtools/syscap_codec/syscap_tool'
src=root/'preloader/panther/system/etc/SystemCapability.json'
data=json.loads(src.read_text())
assert cap not in data['syscap']['os']
data['syscap']['os'].append(cap)
Path('updated.json').write_text(json.dumps(data))
subprocess.run([tool,'-P','-e','-i','updated.json','-o','.'],check=True)
b=(root/'panther/pcid.sc').read_bytes()
a=Path('pcid.sc').read_bytes()
assert len(b)==len(a) and sum(bin(i^j).count('1') for i,j in zip(a,b))==1 and all(i|j==i for i,j in zip(a,b))
old=json.loads((root/'panther/packages/phone/system/etc/syscap.json').read_text())
old['components'].append(dict(component='jsvm',syscap=[cap]))
Path('syscap.json').write_text(json.dumps(old,indent=2)+'\n')
