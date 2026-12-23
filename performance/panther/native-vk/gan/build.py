from pathlib import Path as P
import sys
import subprocess as sp, os, re, hashlib, shutil
work=P(__file__).resolve().parent
w=work.name
assert work.parent==P.cwd() and re.fullmatch(r'diag162\.[a-zA-Z0-9]+',w)
root=P('../..')
env=dict(os.environ)
env['PATH']=str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def verify(p,digest):
 assert hashlib.sha256(P(p).read_bytes()).hexdigest()==digest,p
verify('thirdparty/skia/libskia_canvaskit.z.so','9d09f5c665b90f017903636fdf891e70cb638befab84bc873d1fbe45a2285d74')
rules=re.findall(r'^rule (?:cxx|cc|solink)\n(?:  .*\n)+',P('toolchain.ninja').read_text(),re.M)
assert len(rules)==3
main='pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'\n'+''.join(rules)
def add(name,s):
 global main
 path=P(w)/(name+'.ninja')
 path.write_text(s)
cc=(work/"gpu.ninja").read_text().split('build ')[0]
cc=cc.replace('cflags_cc = ','cflags_cc = -Wno-error -I../../third_party/skia/m133 ').replace('-flto=thin','').replace('-fwhole-program-vtables','').replace('-Werror','-Wno-error')
main+=cc+f'build {w}/native.o: cxx {w}/native.cpp\n'
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-f',work/'all.ninja'],env=env,check=True)
