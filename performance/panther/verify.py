"""Host checks; --tree additionally replays each patch on private copies of the build inputs."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATCHES = ROOT / 'patches'
TESTS = ROOT / 'tests'


def run(*cmd, cwd=ROOT, expected=0):
    code = subprocess.run(cmd, cwd=cwd).returncode
    if code != expected:
        raise RuntimeError(f'{cmd}: exit {code}, expected {expected}')


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest() if file.exists() else None


def curve(header, tmp, patched):
    body = header.read_text()
    start = body.index('    T GetAnimationValue(', body.index('class RSB_EXPORT_TMP RSCurveValueEstimator'))
    (tmp / 'method220.inc').write_text(body[start:body.index('\n    }', start) + 6] + '\n')
    binary = tmp / 'curve'
    run('c++', '-std=c++17', '-O2', '-ffp-contract=off', '-I', tmp,
        TESTS / 'test_curve220.cpp', '-o', binary)
    if patched:
        run(binary, 'patched')
    else:
        run(binary, expected=1)


def verify_patch(name, entry, tree, tmp):
    patch = PATCHES / (name + '.patch')
    assert sha(patch) == entry['sha256'], name
    paths = entry['files']
    assert re.findall(r'^\+\+\+ b/(.+)$', patch.read_text(), re.M) == list(paths)
    if not tree:
        return
    target = tmp / name
    target.mkdir()
    for key, (before, _) in paths.items():
        src = tree / entry['root'] / key
        assert sha(src) == before, src
        dest = target / key
        assert dest.resolve().is_relative_to(target.resolve())
        if before:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())
    if name == 'rotation220':
        curve(dest, tmp, False)
    for index, option in [(1, []), (0, ['--reverse'])]:
        run('git', 'apply', '--whitespace=nowarn', *option, patch, cwd=target)
        for key, digests in paths.items():
            assert sha(target / key) == digests[index], (name, key, index)
        if name == 'rotation220' and index == 1:
            curve(dest, tmp, True)
    print('verified forward and reverse', name, len(paths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, help='OpenHarmony source root with original out/panther baselines')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Assertions must be enabled')
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory).resolve()
        manifest = json.loads((PATCHES / 'sources.json').read_text())
        assert set(manifest) == {p.stem for p in PATCHES.glob('*.patch')}
        for name, entry in manifest.items():
            verify_patch(name, entry, args.tree, tmp)
        for folder in ['gpu', 'scroll']:
            run(sys.executable, '-B', '-m', 'unittest', 'discover', cwd=ROOT / folder)
        for script in ROOT.glob('*/*.sh'):
            run('sh', '-n', script)
        run('c++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-I', ROOT / 'graphics',
            TESTS / 'test_solid276.cpp', '-o', tmp / 'solid')
        run(tmp / 'solid')
        additions = '\n'.join(x[1:] for x in (PATCHES / 'ijk243.patch').read_text().splitlines()
                              if x.startswith('+') and not x.startswith('+++'))
        for fn in ['lead201', 'smooth202']:
            method = re.search(r'static inline \w+ ' + fn + r'\(.*?\n}', additions, re.S)
            assert method, fn
            (tmp / (fn + '.h')).write_text(method.group() + '\n')
            run('cc', '-std=c11', '-O2', '-I', tmp, TESTS / ('test_' + fn + '.c'), '-lm', '-o', tmp / fn)
            run(tmp / fn)
    print('OK', len(manifest), 'patch digests, host tests', 'and source round trips' if args.tree else '(source replay skipped)')


if __name__ == '__main__':
    main()
