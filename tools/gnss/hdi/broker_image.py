"""Create a reproducible, optionally init-managed receiver overlay on gnss01 vendor.img."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re
import shutil
import subprocess
import argparse

if __package__:
    from . import image
else:
    import image

BASE = '859292c4988c5f76e346be1a37254d590245367897591e3147e6a3d142d12598'
SERVICE = '/vendor/lib64/libgnss_interface_service_2.0.z.so'
STOCK_SERVICE = '6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d'
PATCHED_SERVICE = 'deff31f33e772013f0dd78a8d7442c968a5a6e8266a3962502ad312f547d9be7'
PATCHED_MANIFEST = '240d02775379ba6b7027326b02a3e5fdbe68d2f5887e034ccc80647e3102d7a6'
SUPERVISED_MANIFEST = '11893c25784dcb50f8056970d44bac1e5cef18d0339979c357d98229d70b6abe'
INTERVAL_SERVICE = '2bc3c72a35b641ddb1985a44e622c30487a2cb22b4f2ca5bdbc1e188539902db'
INTERVAL_MANIFEST = 'a9dc6e1850f760f845fceb81fdf69869951aa1f8461a4a8782ccacbd7710c0ed'
EXPIRY_MANIFEST = 'a9a2de539be34c6f230c8ca3562f86e92f3f83d19e7b8205c8c723e4b4beb68b'
READY_MANIFEST = '734838eeaa4fd554c43ddffc8791498c70f99a56b17d5e1006a6fcb8dc4a9b42'
INTERVAL_PACKAGES = (INTERVAL_MANIFEST, EXPIRY_MANIFEST, READY_MANIFEST)
MANIFESTS = {
    *INTERVAL_PACKAGES,
    PATCHED_MANIFEST, SUPERVISED_MANIFEST,
    'a1e531f3fc9f85aaaa699d6ade6b1d432233e1402607a556b920e94e44b41ee5',  # broker02
    'e0fbc69a5eb7f307d199d6e9207af8b4effdc13c407d0490265f8fcc223bac4b',  # broker03
    'b471c61a68b4390653519227cc1678c11e646f6d3d140376b9e703b11cd16d54',  # broker04
}
DIR = '/vendor/bin/panther_gnss'
CFG = '/vendor/etc/init/panther_gnss.cfg'
CFG_SOURCE = Path(__file__).with_name('panther_gnss.cfg')
LIB = image.ADAPTER
FILES = {DIR+'/'+name for name in ('broker', 'receiver', 'session-control.sh', 'gps.tar', 'SHA256SUMS')}
# The last write time of the pinned baseline, independent of the build machine.
EPOCH = '0x6b2e37f1'
require = image.require


def expected(package):
    manifest = package/(DIR[1:]+'/SHA256SUMS')
    require(not manifest.is_symlink() and manifest.is_file(), 'missing receiver manifest')
    sha = image.digest(manifest)
    require(sha in MANIFESTS, 'unrecognized receiver package')
    service = None
    if sha in INTERVAL_PACKAGES:
        service = INTERVAL_SERVICE
    elif sha in (PATCHED_MANIFEST, SUPERVISED_MANIFEST):
        service = PATCHED_SERVICE
    return parse_manifest(manifest, sha, service)


def parse_manifest(manifest, sha, service):
    import hashlib
    raw = manifest.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha, 'receiver manifest changed')
    hashes = {DIR+'/SHA256SUMS': sha}
    dependencies = {}
    for row in raw.decode().splitlines():
        sha, name = row.split()
        path = name if name.startswith('/') else DIR+'/'+name
        if path in FILES or path == LIB:
            hashes[path] = sha
        else:
            dependencies[path] = sha
    require(hashes.keys() == FILES | {LIB} and len(dependencies) == 18, 'incomplete broker manifest')
    if service:
        require(dependencies.get(SERVICE) == service, 'missing patched service')
        hashes[SERVICE] = dependencies.pop(SERVICE)
        dependencies[SERVICE] = STOCK_SERVICE
    return hashes, dependencies


def managed_overlay(hashes):
    require(hashes[DIR+'/SHA256SUMS'] in (SUPERVISED_MANIFEST, *INTERVAL_PACKAGES),
            'managed mode needs supervised broker')
    return {**hashes, CFG: image.digest(CFG_SOURCE)}


def metadata(path):
    if path == CFG:
        return 0o644, 'vendor_etc_file'
    if path in (LIB, SERVICE):
        return 0o644, 'vendor_lib_file'
    return (0o700 if path in (DIR, DIR+'/broker', DIR+'/receiver') else 0o600), 'vendor_bin_file'


def overlay(hashes):
    result = {}
    for path in sorted(hashes.keys() | {DIR}):
        mode, label = metadata(path)
        attr = 'security.selinux (30) = "u:object_r:'+label+':s0\\000"'
        result[path] = ('dir' if path == DIR else 'file', hashes.get(path), mode, 0, 0, (attr,))
    return result


def validate_base(before, dependencies):
    for path, sha in {**image.PAYLOAD, **dependencies}.items():
        require(path in before and before[path][:2] == ('file', sha), 'base mismatch '+path)
    require(not (before.keys() & (FILES | {DIR, CFG})), 'receiver path already exists')


def compare(before, after, hashes):
    target = overlay(hashes)
    require(set(after) == set(before) | FILES | {DIR} | ({CFG} & hashes.keys()), 'unexpected paths')
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    require(changed == target.keys(), 'unexpected changes '+str(sorted(changed ^ target.keys())))
    for path, entry in target.items():
        require(after[path] == entry, 'content, ownership, mode or SELinux mismatch '+path)
    for key in {LIB, SERVICE} & hashes.keys():
        require(before[key][2:] == after[key][2:], 'library metadata changed '+key)


def space(img, work):
    stats = image.debug(img, ['stats'], work)
    def value(key):
        return int(re.search('^'+key+r':\s+(\d+)', stats, re.M)[1])
    block = value('Block size')
    require(value('Block count') * block == img.stat().st_size, 'filesystem geometry')
    return dict(bytes=img.stat().st_size, free_inodes=value('Free inodes'),
                free_blocks=value('Free blocks'), block_size=block,
                available_bytes=(value('Free blocks')-value('Reserved block count')) * block)


def apply(img, package, work, hashes):
    commands = ['set_current_time '+EPOCH]
    for index, path in enumerate(sorted(hashes.keys() | {DIR})):
        dst = path[7:]
        mode, label = metadata(path)
        if path == DIR:
            commands.append('mkdir '+dst)
        else:
            src = CFG_SOURCE if path == CFG else package/path[1:]
            require(not src.is_symlink() and src.is_file(), 'payload input '+path)
            staged = work/f'entry{index}'
            shutil.copyfile(src, staged)
            require(image.digest(staged) == hashes[path], 'payload mismatch '+path)
            if path in (LIB, SERVICE):
                commands.append('rm '+dst)
            commands.append(f'write {staged.name} {dst}')
        bits = mode | (0o40000 if path == DIR else 0o100000)
        commands.extend([f'sif {dst} mode 0{bits:o}', f'sif {dst} uid 0', f'sif {dst} gid 0'])
        (work/label).write_bytes(f'u:object_r:{label}:s0'.encode()+b'\0')
        commands.append(f'ea_set -f {label} {dst} security.selinux')
        commands.extend(f'sif {dst} {key} {EPOCH}' for key in ('atime', 'ctime', 'mtime', 'crtime'))
    image.debug(img, commands, work, True)


def build(base, package, dest, *, managed=False):
    require(not dest.exists() and not dest.is_symlink(), 'output exists')
    require(not base.is_symlink() and image.digest(base) == BASE, 'gnss01 vendor mismatch')
    hashes, dependencies = expected(package)
    if managed:
        hashes = managed_overlay(hashes)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        out = work/'output'
        out.mkdir()
        vendor = out/'vendor.img'
        shutil.copyfile(base, vendor)
        require(image.digest(vendor) == BASE, 'unexpected baseline copy')
        subprocess.run(['e2fsck', '-fn', vendor], capture_output=True, check=True)
        before = image.snapshot(vendor)
        validate_base(before, dependencies)
        initial = space(vendor, work)
        apply(vendor, package, work, hashes)
        check = subprocess.run(['e2fsck', '-fn', vendor], text=True, capture_output=True, check=True)
        after = image.snapshot(vendor)
        compare(before, after, hashes)
        final = space(vendor, work)
        require(final['bytes'] == initial['bytes'] and final['available_bytes'] > 0 and
                initial['free_inodes']-final['free_inodes'] == len(FILES)+1+int(managed), 'space mismatch')
        require(image.digest(base) == BASE, 'source changed')
        result = image.digest(vendor)
        report = dict(source='gnss01', input=BASE, output=result, manual_serve=not managed, device_tested=False,
                      before_entries=len(before), after_entries=len(after), before_space=initial, after_space=final,
                      dependencies=dependencies, e2fsck=check.stdout.splitlines(),
                      retained_hdf={path: after[path][1] for path in image.PAYLOAD if path != LIB},
                      changes={path: dict(before=before.get(path), after=after[path]) for path in overlay(hashes)})
        (out/'broker.json').write_text(json.dumps(report, sort_keys=True, indent=2)+'\n')
        (out/'SHA256SUMS').write_text(result+'  vendor.img\n')
        out.rename(dest)
        print('vendor.img', result, 'entries', len(before), len(after), 'available', final['available_bytes'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--managed', action='store_true', help='start the multi-session listener at boot')
    parser.add_argument('base', type=Path)
    parser.add_argument('package', type=Path)
    parser.add_argument('dest', type=Path)
    build(**vars(parser.parse_args()))
