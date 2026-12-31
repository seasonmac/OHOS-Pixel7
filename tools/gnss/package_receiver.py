"""Build an offline, opt-in Pixel 7 GNSS diagnostic service from private CP2A inputs."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

SRC = Path(__file__).resolve().parent
ROOT = SRC.parents[1]
OHOS = {'adapter-probe', 'vendorGnssAdapter.so', 'runner'}
EXEC = {'adapter-probe', 'runner', 'gps-client', 'gpsd', 'lhd'}
# Include preloads, HAL and dlopen-only entry points alongside executable roots.
BIONIC = {'gps-client', 'gpsd', 'lhd', 'gps.default.so', 'session-events.so',
          'libsitril-client.so', 'libsitril-gps.so', 'offline.so', 'libhardware_legacy.so'}


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'not a plain input: {path.name}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def closure(files, external, needed):
    if not BIONIC <= files.keys() or not OHOS <= files.keys():
        raise ValueError('missing runtime entry point')
    graph, deps = {}, {}
    pending = sorted(files.keys() - OHOS) + ['linker64']
    while pending:
        name = pending.pop()
        if name in graph:
            continue
        if not re.fullmatch(r'[a-zA-Z0-9_+@.-]+', name) or name in OHOS:
            raise ValueError('bad Bionic dependency ' + name)
        path = files.get(name, external/name)
        if name not in files:
            deps['/vendor/panther/'+name] = digest(path)
        graph[name] = needed(path)
        pending.extend(graph[name])
    for name in sorted(OHOS):
        graph[name] = needed(files[name])
        if graph[name] != ['libc.so']:
            raise ValueError('unexpected OHOS dependencies for ' + name)
    return graph, deps


def elf(path):
    sdk = Path(os.environ.get('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
    text = subprocess.check_output([sdk/'llvm/bin/llvm-readelf', '-h', '-d', path], text=True)
    if not re.search(r'Machine:\s+AArch64', text) or 'ELF64' not in text:
        raise ValueError('unexpected architecture ' + path.name)
    return sorted(re.findall(r'\(NEEDED\).*?\[(.*?)\]', text))


def normalized(source, dest, staging):
    files = {}
    seen = set()
    with tarfile.open(source, 'r:') as src, tarfile.open(dest, 'w', format=tarfile.USTAR_FORMAT) as out:
        for item in src:
            name = item.name
            if not item.isfile() or not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.+-]*', name) or name in seen:
                raise ValueError('invalid session member ' + name)
            seen.add(name)
            data = src.extractfile(item).read()
            info = tarfile.TarInfo(name)
            info.mode = 0o700 if name in EXEC else 0o600
            info.size = len(data)
            out.addfile(info, io.BytesIO(data))
            if data.startswith(b'\x7fELF'):
                files[name] = staging/name
                files[name].write_bytes(data)
    required = {'session-device.sh', 'receiver.sh', 'SensorHub.patch', 'gps.xml', 'lhd.conf'}
    if seen - files.keys() != required:
        raise ValueError('unexpected session data files')
    return files


SERVICE = '/vendor/lib64/libgnss_interface_service_2.0.z.so'
SERVICE_SHA = '2bc3c72a35b641ddb1985a44e622c30487a2cb22b4f2ca5bdbc1e188539902db'


def build(inputs, vendor, out, broker=False, patched_service=False):
    if not broker and os.getenv('GNSS_BROKER_TEST_SECONDS', '60') != '60':
        raise ValueError('short test limit requires --broker')
    if patched_service and (not broker or os.getenv('GNSS_BROKER_MODE') != 'multi'):
        raise ValueError('patched service requires --broker and GNSS_BROKER_MODE=multi')
    if out.exists():
        raise FileExistsError(out)
    debugfs = os.environ.get('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        base = Path(tmp).resolve()
        for name in ('libsitril-client.so', 'location_vendor_lib.h', 'lhd.conf', 'gps.xml', 'SensorHub.patch'):
            digest(inputs/name)
            shutil.copyfile(inputs/name, base/name)
        (base/'stage').symlink_to((inputs/'stage').resolve(), target_is_directory=True)
        subprocess.run(['bash', 'tools/gnss/build-lhd-wake.sh', base/'lhd-wake.so'], cwd=ROOT, check=True)
        subprocess.run(['bash', 'tools/gnss/build-session.sh', base, '1'], cwd=ROOT,
                       env=dict(os.environ, VENDOR_IMG=str(vendor.resolve())), check=True)
        pinned = {path: sha for sha, path in map(str.split, (SRC/'receiver-vendor.sha256').read_text().splitlines())}
        (base/'panther').mkdir()
        commands = ''.join(f"dump /{path[8:]} {path[8:]}\n" for path in pinned)
        (base/'lib64').mkdir()
        subprocess.run([debugfs, '-f', '-', vendor.resolve()], cwd=base,
                       text=True, input=commands, stdout=subprocess.PIPE, check=True)
        for path, sha in pinned.items():
            if digest(base/path[8:]) != sha:
                raise ValueError('vendor dependency mismatch ' + path)
        dest = base/'output'
        pkg = dest/'vendor/bin/panther_gnss'
        pkg.mkdir(parents=True)
        extract = base/'extract'
        extract.mkdir()
        files = normalized(base/'gps.tar', pkg/'gps.tar', extract)
        graph, deps = closure(files, base/'panther', elf)
        deps.update({k: v for k, v in pinned.items() if k.startswith('/vendor/lib64/')})
        if deps != pinned:
            raise ValueError('dependency set changed')
        shutil.copyfile(SRC/'receiver-entry.sh', pkg/'receiver')
        shutil.copyfile(SRC/'session-control.sh', pkg/'session-control.sh')
        if broker:
            subprocess.run(['bash', 'tools/gnss/build-broker.sh', base, dest/'vendor'], cwd=ROOT, check=True)
            for path in [pkg/'broker', dest/'vendor/lib64/vendorGnssAdapter.so']:
                graph[str(path.relative_to(dest))] = elf(path)
                if graph[str(path.relative_to(dest))] != ['libc.so']:
                    raise ValueError('unexpected dependencies ' + path.name)
            deps['/vendor/lib64/vendorGnssAdapter.so'] = digest(dest/'vendor/lib64/vendorGnssAdapter.so')
        if patched_service:
            subprocess.run(['bash', SRC/'hdi/death/link.sh', base/'link'], cwd=ROOT, check=True)
            service = dest/SERVICE[1:]
            shutil.copyfile(base/'link/candidate.so', service)
            service.chmod(0o644)
            if digest(service) != SERVICE_SHA or elf(service) != ['libc++.so', 'libc.so', 'libhilog.so', 'libutils.z.so']:
                raise ValueError('service binary or dependencies changed')
            graph[SERVICE[1:]] = elf(service)
            deps[SERVICE] = SERVICE_SHA
        hashes = {p.name: digest(p) for p in pkg.iterdir()}
        hashes.update(deps)
        (pkg/'SHA256SUMS').write_text(''.join(f'{v}  {k}\n' for k, v in sorted(hashes.items())))
        pkg.chmod(0o700)
        for p in pkg.iterdir():
            p.chmod(0o700 if p.name in ('receiver', 'broker') else 0o600)
        manifest = dict(needed=graph, external=deps, payload={p.name: digest(p) for p in pkg.iterdir()},
                        members={name: digest(p) for name, p in files.items()})
        (dest/'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True)+'\n')
        dest.rename(out)
        print(f'receiver_dependencies={len(deps)} packaged_elf={len(files)} payload={hashes["gps.tar"]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('inputs', 'vendor', 'out'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--broker', action='store_true')
    parser.add_argument('--patched-service', action='store_true')
    args = parser.parse_args()
    build(args.inputs, args.vendor, args.out, args.broker, args.patched_service)
