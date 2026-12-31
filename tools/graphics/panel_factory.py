"""Read the verified Android image locally and match loaded panther module build IDs."""
import hashlib
from pathlib import Path
import re
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
NAMES = ['panel-samsung-s6e3fc3-p10', 'panel-samsung-drv', 'exynos-drm']


def verify(image, serial, out):
    def shell(command):
        return subprocess.check_output(['hdc','-t',serial,'shell',command],text=True).strip()
    if shell('param get ohos.boot.hardware') != 'panther':
        raise ValueError('not panther')
    pinned, = [line.split()[0] for line in (ROOT/'baselines/phone162.sha256').read_text().splitlines()
               if line.endswith('  vendor_kernel_boot.img')]
    if hashlib.sha256(image.read_bytes()).hexdigest() != pinned:
        raise ValueError('unexpected vendor_kernel_boot')
    boot = shell('cat /proc/sys/kernel/random/boot_id')
    print(boot, pinned)
    firmware = runpy.run_path(str(ROOT/'scripts/import-modules.py'))['firmware']
    modules = {name[:-3]:data for name,data in firmware(image) if name[:-3] in NAMES}
    for name in NAMES:
        data = modules[name]
        note = shell('od -An -tx1 /sys/module/'+name.replace('-','_')+'/notes/.note.gnu.build-id')
        if not re.fullmatch(r'[0-9a-f\s]+',note):
            raise ValueError(name+' unavailable')
        note = bytes.fromhex(note)
        if len(note) != 36 or note[:16] != bytes.fromhex('040000001400000003000000474e5500') or data.count(note) != 1:
            raise ValueError(name+' build ID mismatch')
        print(name,note[16:].hex(),hashlib.sha256(data).hexdigest())
    if shell('cat /proc/sys/kernel/random/boot_id') != boot:
        raise ValueError('device rebooted')
    with out.open('xb') as f:
        f.write(modules[NAMES[0]])


if __name__ == '__main__':
    verify(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
