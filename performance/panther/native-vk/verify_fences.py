"""Require all exported descriptors and all per-pixel checks in each run."""
from pathlib import Path
import re
import sys

def check(text, vulkan, frames=256):
    if vulkan:
        pattern = r'release rc=0 fd=[0-9]+ waits=1'
        success = f'verified OHOS swapchain {frames}x1080x2400'
        required = ['Mali-G710 vendor=13b5', 'device queue pass']
    else:
        pattern = r'egl release fd=[0-9]+'
        success = f'verified {frames} windows'
        required = ['renderer=Mali-G710', 'EGLImage verified', 'damage extension 1, pitch 4352']
    if sum(bool(re.fullmatch(pattern, line)) for line in text.splitlines()) != frames:
        raise ValueError('missing release fence')
    if any(token not in text for token in required+[success]) or text.splitlines()[-1]!='rc=0':
        raise ValueError('incomplete pixel validation')

if __name__ == '__main__':
    if len(sys.argv)!=4:
        sys.exit('expected Vulkan, GLES2, GLES3 log files')
    for i, name in enumerate(sys.argv[1:]):
        check(Path(name).read_text(), i==0)
        print(name, '256 fence exports and pixel checks passed')
