"""Cross-check final device output, independent of a Vulkan or EGL environment override."""
from pathlib import Path
import re,sys

def check(report, expected):
    for line in expected.splitlines():
        if line and line not in report.splitlines():
            raise ValueError("missing file digest "+line)
    for field in ('GL_VENDOR: ARM','GL_RENDERER: Mali-G710','device queue pass',
                  'verified OHOS swapchain 32x1080x2400','crw-rw---- 1 graphics shader_cache'):
        if field not in report:
            raise ValueError(field)
    if report.count("verified 32 windows")!=2 or report.count("EGLImage verified")!=2:
        raise ValueError("GLES window tests")
    values=re.findall(r'frames=(\d+) submitted=(\d+) fallback=(\d+) lost=(\d+)',report)
    if not values or any(int(a)<=0 or a!=b or c!='0' or d!='0' for a,b,c,d in values):
        raise ValueError("RS screen counters")
    return int(values[-1][0])

if __name__=='__main__':
    print('verified system frames',check(Path(sys.argv[1]).read_text(),
                                        Path(__file__).with_name('tested.sha256').read_text()))
