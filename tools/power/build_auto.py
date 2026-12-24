"""Run inside an isolated subdirectory of the configured out/panther."""
import os
from pathlib import Path
import re
import subprocess

work = Path(__file__).resolve().parent
os.chdir(work.parent)
name = work.name
if not re.fullmatch(r'auto\.[a-zA-Z0-9]+', name):
    raise ValueError("expected a directory created with mktemp -d auto.XXXXXXXX")
base = Path('obj/base/powermgr/power_manager/utils/shell/power-shell.ninja').read_text()
rules = Path('toolchain.ninja').read_text()
spec = f'builddir = {name}\n'
for rule in ['cxx', 'link']:
    block = rules.split('rule '+rule+'\n', 1)[1].split('\nrule ', 1)[0]
    spec += 'rule '+rule+'\n'+re.sub(r'  pool = .*\n', '', block+'\n').replace('/usr/bin/ccache ', '')
spec += base.split('build obj/')[0].replace('target_output_name = power-shell', 'target_output_name = auto-test')
deps, flags = base.split(': link ', 1)[1].split('\n', 1)
deps = deps.split(' |')[0].split()[2:]
spec += f'build {name}/auto.o: cxx {name}/auto.cpp\n  source_file_part = auto.cpp\n  source_name_part = auto\n'
spec += f'build {name}/auto-test: link {name}/auto.o ' + ' '.join(deps) + '\n'
spec += flags.replace('output_dir = powermgr/power_manager', 'output_dir = '+name).replace(
    'power-shell', 'auto-test').replace('-Wl,--thinlto-cache-dir=thinlto-cache', '-Wl,--thinlto-cache-dir='+name+'/cache')
(work/'exe.unstripped'/name).mkdir(parents=True, exist_ok=True)
(work/'build.ninja').write_text(spec.replace('root_out_dir = .', 'root_out_dir = '+name))
os.environ['PATH'] = str(Path('../../prebuilts/python/linux-x86/current/bin').resolve())+':'+os.environ['PATH']
subprocess.run(['../../prebuilts/build-tools/linux-x86/bin/ninja', '-f', work/'build.ninja', name+'/auto-test'], check=True)
