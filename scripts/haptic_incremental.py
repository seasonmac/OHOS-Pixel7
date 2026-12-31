"""Extend input01 with an isolated HDF vibrator host and the CS40L26 VDI."""
import json
from pathlib import Path
import struct
import sys

from capture_incremental import R2, assemble, require, require_hash

INPUT = dict(R2, **{
    'system.img': 'da20e05207302d3ac45afcd176da100f67849678afc694924c928538bd9e5447',
    'vendor.img': 'd0b2f0b4b092aaea93251316d72718bfa67db1a83e03d0ce2bfff3be05817a96',
    'super.img': 'e052cd90b0e6c44687c916e0169c414ef58cceb2cfbd530d6b49671068da500b',
})


def host(raw):
    config = json.loads(raw)
    services = config['services']
    require(len(services) == 9 and all(s['path'][2] == str(i) for i, s in enumerate(services))
            and not any(s['name'] == 'vibrator_host' for s in services), 'unexpected HDF services')
    services.append(dict(name='vibrator_host',
                         path=['/vendor/bin/hdf_devhost', '-i', '9', '-n', 'vibrator_host'],
                         uid='vibrator_host', gid=['vibrator_host', 'input'], caps=[],
                         secon='u:r:vibrator_host:s0'))
    return (json.dumps(config, indent=2)+'\n').encode()


def extend(raw, new):
    prefix = bytearray(raw)
    delta = len(new) - len(raw)
    require(delta > 0 and new[len(raw):].startswith(b'\x01vibrator\0'), 'missing vibrator host')
    for offset in (16, 26, 56):
        size, = struct.unpack_from('<I', prefix, offset)
        require(offset + 4 + size == len(raw), 'HCB container size')
        struct.pack_into('<I', prefix, offset, size + delta)
    require(new.startswith(prefix), 'existing HCB host changed')
    return new


def build(current, lp, artifacts, payload, dest):
    hcb = payload/'extended.hcb'
    lib = payload/'libhdi_vibrator_impl.z.so'
    require_hash(hcb, 'ebbdfdbd613843af1e5c976b56876a9312b718efcc3ebb89fd7800f3b114af76')
    require_hash(lib, '116702f3311ae1908db56a7a3ad2ec30ad4d8f056fc452d89fc135e483c66f4b')
    changes = [('/vendor/etc/init/hdf_devhost.cfg', host, 'vendor_etc_file'),
               ('/vendor/etc/hdfconfig/hdf_default.hcb', lambda raw: extend(raw, hcb.read_bytes()), 'vendor_etc_file'),
               ('/vendor/lib64/'+lib.name, lambda _: lib.read_bytes(), 'vendor_lib_file')]
    assemble(current, lp, artifacts, dest, INPUT, changes, 'haptic.json')


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
