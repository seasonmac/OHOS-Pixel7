"""Build a comparison and a patched GNSS DSO using existing panther Ninja inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess

if __package__:
    from .stage_session import PIN, SOURCE, patch_series, stage
else:
    from stage_session import PIN, SOURCE, patch_series, stage

LIB = 'liblbsservice_gnss.z.so'
STOCK = '9511eb00aec0d67dc9b216bc6131db7d0f883fe98761a87904b814fb423ec3a0'
TARGET = Path('location/location')/LIB
BASE = Path('obj/base/location/location/services/location_gnss/gnss')
OBJECT = BASE/'source/lbsservice_gnss/gnss_ability.o'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(root, output, recover_stop=False):
    root, output = root.resolve(), output.resolve()
    cwd = root/'out/panther'
    if digest(cwd/TARGET) != STOCK or output.is_relative_to(root):
        raise ValueError('expected gnss01 output and a separate scratch path')
    output.mkdir(parents=True, exist_ok=False)
    ninja = root/'prebuilts/build-tools/linux-x86/bin/ninja'
    llvm = root/'prebuilts/clang/ohos/linux-x86_64/llvm/bin'
    patches = [{'file': path.name, 'sha256': digest(path), 'result_sha256': expected}
               for path, expected in patch_series(recover_stop)]
    patched = stage(root, output/'src', 'panther', recover_stop=recover_stop)
    rules = (cwd/'toolchain.ninja').read_text()
    # Ask Ninja to expand response files, without building any in-tree targets.
    subset = output/'subset.ninja'
    lines = []
    for name in ('stamp', 'cxx', 'solink'):
        rule = re.search(r'^rule '+name+r'\n(?:  .*\n)+', rules, re.M)
        if not rule:
            raise ValueError(name)
        block = rule[0]
        if name == 'solink':
            # This GN revision quotes the @file path. Ninja compdb -x
            # recognizes only unquoted paths. Expand the same rule in place.
            rsp = re.search(r'^  rspfile_content = (.*)$', block, re.M)[1]
            block = re.sub(r'@"[^"]+\.rsp"', lambda _: rsp, block, count=1)
        lines.extend(line for line in block.splitlines() if not line.startswith('  pool ='))
    lines.append((cwd/BASE/'lbsservice_gnss.ninja').read_text())
    subset.write_text('\n'.join(lines)+'\n')
    db = json.loads(subprocess.check_output([ninja, '-f', subset, '-t', 'compdb', '-x'], cwd=cwd))
    def args(target):
        row, = (r for r in db if r['output'] == str(target))
        return shlex.split(row['command'])
    compile_cmd = args(OBJECT)
    if compile_cmd[0] == '/usr/bin/ccache':
        compile_cmd.pop(0)
    inputs = [(cwd/arg).resolve() for arg in compile_cmd if not arg.startswith('-') and arg.endswith('.cpp')]
    if '-c' not in compile_cmd or inputs != [root/SOURCE]:
        raise ValueError('expected gnss_ability.cpp as the only compile input')
    link = args(TARGET)
    link = link[link.index('--')+1:]
    if any(Path(cmd[0]).name != 'clang++' for cmd in (compile_cmd, link)):
        raise ValueError('unexpected compiler')
    if any(flag.startswith('@') for flag in link) or link.count(str(OBJECT)) != 1:
        raise ValueError('unexpanded or ambiguous object')
    def replace(cmd, flag, value):
        if cmd.count(flag) != 1:
            raise ValueError(flag)
        cmd[cmd.index(flag)+1] = str(value)
    def symbols(path):
        data = subprocess.check_output([llvm/'llvm-nm', '-D', '--defined-only', path], text=True)
        return sorted(line.split()[-1] for line in data.splitlines() if line.strip())
    def needed(path):
        data = subprocess.check_output([llvm/'llvm-readelf', '-d', path], text=True)
        return [s.strip() for s in data.splitlines() if '(NEEDED)' in s or '(SONAME)' in s]
    for variant in ('baseline', 'candidate'):
        dest = output/variant
        dest.mkdir()
        cmd = link.copy()
        if variant == 'candidate':
            obj = dest/'gnss_ability.o'
            replace(compile_cmd, '-MF', dest/'deps.d')
            # Keep __FILE__ and the ThinLTO source identity independent of
            # the temporary directory. Only this Clang process sees the patch.
            overlay = dest/'overlay.json'
            overlay.write_text(json.dumps({'version': 0, 'use-external-names': False, 'roots': [
                {'type': 'file', 'name': str(root/SOURCE), 'external-contents': str(patched)}]}))
            compile_cmd.extend(['-ivfsoverlay', str(overlay)])
            replace(compile_cmd, '-o', obj)
            subprocess.run(compile_cmd, cwd=cwd, check=True)
            cmd[cmd.index(str(OBJECT))] = str(obj)
        replace(cmd, '-o', dest/'full.so')
        cmd = ['-Wl,--thinlto-cache-dir='+str(output/'cache') if x.startswith('-Wl,--thinlto-cache-dir=') else x
               for x in cmd]
        subprocess.run(cmd, cwd=cwd, check=True)
        so = dest/LIB
        subprocess.run([llvm/'llvm-strip', '--strip-unneeded', '-o', so, dest/'full.so'], check=True)
        if bytes(str(output), 'utf-8') in so.read_bytes():
            raise ValueError('embedded build directory')
        if symbols(so) != symbols(cwd/TARGET) or needed(so) != needed(cwd/TARGET):
            raise ValueError(variant+' dynamic interface mismatch')
        print(variant, digest(so), 'exports', len(symbols(so)), 'dynamic entries', len(needed(so)))
    if digest(output/'baseline'/LIB) == digest(output/'candidate'/LIB) or digest(cwd/TARGET) != STOCK:
        raise ValueError('expected an isolated change')
    if digest(root/SOURCE) != PIN or digest(patched) != patches[-1]['result_sha256']:
        raise ValueError('source changed during build')
    manifest = {
        'recover_stop': recover_stop, 'source_sha256': PIN, 'patches': patches,
        'installed_sha256': STOCK, 'library': LIB,
        'baseline_sha256': digest(output/'baseline'/LIB), 'candidate_sha256': digest(output/'candidate'/LIB)
    }
    (output/'build.json').write_text(json.dumps(manifest, sort_keys=True, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--recover-stop', action='store_true')
    options = parser.parse_args()
    build(options.root, options.output, options.recover_stop)
