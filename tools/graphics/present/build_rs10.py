"""Run from the hdr01 out/panther directory with video.h in a fresh rs10.* folder."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess

work = Path(__file__).resolve().parent
if work.parent != Path.cwd() or not re.fullmatch(r'rs10\.[a-zA-Z0-9]+', work.name):
    raise SystemExit('expected isolated rs10 directory')
dest = work.name
snap = 'rsSnap.5pGEXOGM'
owner = 'rsOwner.Hdm4lPrl/rs'
engine = 'rs_base_render_engine'
lib = 'librender_service.z.so'


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f'unexpected input {path}')


verify(Path(snap)/lib, '9ec332279e63d59a25d854e551464a04afe81ae38a307ac10f6f47f02b2127fc')
verify(Path(owner)/'video.h', 'ecd748b42900a556ce85360381283f38b469ebf9ff263140b8289900df445633')
shutil.copyfile(Path(owner)/(engine+'.cpp'), work/(engine+'.cpp'))
cc = (Path(owner)/(engine+'.ninja')).read_text()
cc = cc.replace('include_dirs = ', f'include_dirs = -I{dest} ')
cc = cc.replace(f'{owner}/{engine}.', f'{dest}/{engine}.')
link = (Path(snap)/'all.ninja').read_text()
link = link.replace(f'subninja {snap}/rs_surface_capture_task_parallel.ninja', f'subninja {dest}/engine.ninja')
link = link.replace(snap, dest).replace(f'{dest}/rs_surface_capture_task_parallel.o',
                                         f'{snap}/rs_surface_capture_task_parallel.o')
link = link.replace(f'{owner}/{engine}.o', f'{dest}/{engine}.o')
if f'{dest}/{engine}.o' not in link or f'build {dest}/{engine}.o: cxx {dest}/{engine}.cpp' not in cc:
    raise SystemExit('unexpected link inputs')
(work/'engine.ninja').write_text(cc)
(work/'all.ninja').write_text(link)
(work/'python').symlink_to('/usr/bin/python3')
env = dict(os.environ, PATH=str(work)+':'+os.environ['PATH'], CCACHE_DISABLE='1', TMPDIR=str(work))
subprocess.run(['../../prebuilts/build-tools/linux-x86/bin/ninja', '-f', work/'all.ninja',
                '-j2', dest+'/'+lib], check=True, env=env)
print(hashlib.sha256((work/lib).read_bytes()).hexdigest(), lib)
