"""Cross-check WebGL pixel callback and the OHOS browser process."""
import sys
from pathlib import Path
from urllib.parse import unquote
import re

def check(callback, processes):
    result=unquote(callback)
    if not re.search(r'^RESULT PASS_SHADER_32 Mali-G710 WebGL 2\.0 ',result,re.M):
        raise ValueError("shader verification missing")
    for block in re.split(r'^pid=',processes,flags=re.M):
        if 'ohos.browser' not in block:continue
        if not re.search(r'Uid:\s+[1-9][0-9]{6,}',block):continue
        if not re.search(r'Groups:.*\b3099\b',block):continue
        if all(l in block for l in ['libpanther_egl.so','libpanther_mali.so','-> /dev/mali0']):
            return True
    raise ValueError("no matching unprivileged browser with GPU access")

if __name__=='__main__':
    p=Path(sys.argv[1])
    print("WebGL 2 verified",check(p.read_text(),Path(str(p)+'.maps').read_text()))
