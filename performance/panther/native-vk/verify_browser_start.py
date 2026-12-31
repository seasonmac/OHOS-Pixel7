"""Check a fresh browser's swap history independently of the JS callback."""
from pathlib import Path
import re
import sys
from verify_app import check


def startup(processes, log):
    pids = re.findall(r'^pid=(\d+)\n[^\n]*ohos\.browser\s*$', processes, re.M)
    if len(pids) != 1:
        raise ValueError('missing or ambiguous browser pid')
    lines = [s for s in log.splitlines()
             if len(s.split(None, 4)) >= 5 and s.split(None, 4)[2] == pids[0]]
    errors = [s for s in lines if re.search(
        r'PantherWindow:|SwapBuffers(?:WithDamage)? failed|lost via Skia OOM|Context lost during MakeCurrent',s)]
    if errors:
        raise ValueError(errors[0])
    if not any('first call SwapBuffers' in s for s in lines):
        raise ValueError('first swap absent from hilog')
    return int(pids[0])


if __name__ == '__main__':
    path = Path(sys.argv[1])
    processes = Path(str(path)+'.maps').read_text(errors='replace')
    print('browser', startup(processes, Path(sys.argv[2]).read_text(errors='replace')))
    print('WebGL 2 verified', check(path.read_text(), processes))
