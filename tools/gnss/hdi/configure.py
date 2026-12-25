"""Generate only GNSS HDF registration files from fth-pps01, no image writes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BASE = {
    '/etc/hdfconfig/hdf_default.hcb': 'ebbdfdbd613843af1e5c976b56876a9312b718efcc3ebb89fd7800f3b114af76',
    '/etc/init/hdf_devhost.cfg': '6809c10f4fa80b2effcd509bb7449cdbee851a3774847b1c345acc552be044f8',
    '/lib64/liblocation_gnss_hdi_driver.z.so': '807972285be3b86f9aefd97e90dc8bec38715957dc55d3a9d66786557b994669',
    '/lib64/liblocation_gnss_stub_2.0.z.so': '5269a59536ea8f5021de3946cdd694869473d8272cdea768bc95fc3244896c5f',
    '/lib64/libgnss_interface_service_2.0.z.so': '6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d',
}
HOST = dict(name='location_host', path=['/vendor/bin/hdf_devhost', '-i', '10', '-n', 'location_host'],
            uid='location_host', gid=['location_host'], secon='u:r:location_host:s0')


def check_extension(raw, new, node="location"):
    # As in scripts/haptic_incremental.py, only the top-level sizes can change
    # before the appended host. Reject any reordered nodes, even if names match.
    prefix = bytearray(raw)
    if not new[len(raw):].startswith(b'\x01' + node.encode('ascii') + b'\0'):
        raise ValueError('missing appended ' + node + ' host')
    for offset in (16, 26, 56):
        if struct.unpack_from('<I', raw, offset)[0] != len(raw)-offset-4:
            raise ValueError('unexpected HCB container length')
        struct.pack_into('<I', prefix, offset, len(new)-offset-4)
    if not new.startswith(prefix):
        raise ValueError('changed existing HDF host')


def extend(hc, hcb, cfg, *, host=HOST, node="location", fragment=HERE/"host.hcs"):
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)

        def run(*args):
            subprocess.run([hc.resolve(), *args], cwd=wd, check=True)

        (wd/'base.hcb').write_bytes(hcb)
        run('-d', 'base.hcb')
        source = (wd/'base.d.hcs').read_text().rstrip().replace('0xFFFFFFFFFFFFFFF8', '-8')
        if not source.endswith('    }\n}') or host['name'] in source:
            raise ValueError('unexpected starting host table')
        (wd/'base.d.hcs').write_text(source)
        run('-o', 'test.hcb', 'base.d.hcs')
        if (wd/'test.hcb').read_bytes() != hcb:
            raise ValueError('lossy HCB round trip')
        (wd/'extended.hcs').write_text(source[:-7] + fragment.read_text() + '    }\n}\n')
        run('extended.hcs')
        new = (wd/'extended.hcb').read_bytes()
        check_extension(hcb, new, node)
        run('-s', '-o', 'generated.cfg', 'extended.hcs')
        services = json.loads((wd/'generated.cfg').read_text())['services']
        added, = [s for s in services if s['name'] == host['name']]
        orig = json.loads(cfg)
        index = int(host['path'][2])
        if (len(services) != index + 1 or len(orig['services']) != index or added != host or
                {s['name']:s['path'] for s in services if s != added} !=
                {s['name']:s['path'] for s in orig['services']}):
            raise ValueError('unexpected generated host configuration')
        orig['services'].append(added)
        return new, (json.dumps(orig, indent=2)+'\n').encode()


def generate(hc, image, dest):
    data = {}
    for path, expected in BASE.items():
        blob = subprocess.check_output([os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'),
                                        '-R', 'cat '+path, image])
        if sha256(blob).hexdigest() != expected:
            raise ValueError('unexpected baseline '+path)
        data[Path(path).name] = blob
    hcb, cfg = extend(hc, data['hdf_default.hcb'], data['hdf_devhost.cfg'])
    dest.mkdir(parents=True, exist_ok=True)
    for name, blob in [('hdf_default.hcb', hcb), ('hdf_devhost.cfg', cfg)]:
        with (dest/name).open('xb') as target:
            target.write(blob)
        print(sha256(blob).hexdigest(), name)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('usage: configure.py HC_GEN VENDOR_IMG OUTPUT_DIR')
    generate(*map(Path, sys.argv[1:]))
