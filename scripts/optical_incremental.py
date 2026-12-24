"""Overlay the verified optical service and worker on rotation01."""
from pathlib import Path
import sys

from capture_incremental import SHA, assemble, require
from rotation_incremental import HAPTIC

ROTATION = dict(HAPTIC, **{
    'super.img': '91cdd412ff57a498c0be5e922005b1f95573ed922a9f1f3aaf067ea78b469a1b',
    'system.img': 'ae4a4d5dbbb3bc7cad85978990ab06f0ae617d2f46f3f22f80bfa37d5e549e6e',
})
WORKER = '/vendor/bin/panther_usf/bridge'
SERVICE = '/system/lib64/libsensor_service.z.so'


def replacement(source, before, after):
    def update(old):
        require(SHA(old).hexdigest() == before, 'unexpected control '+source.name)
        new = source.read_bytes()
        require(SHA(new).hexdigest() == after, 'unexpected build '+source.name)
        return new
    return update


def build(current, lp, artifacts, binaries, dest):
    worker = replacement(binaries/'bridge',
        '31c9763ba600b62f933dbfade6650fe32f956c8c7e1bcadcb65a4d13752bb3ea',
        '96530ca3b925eedd5a0a41e12582c829d17eb05afbda5d789d0edc33a5d54b14')
    service = replacement(binaries/'libsensor_service.z.so',
        '3ec70b5f9ac72b9b3aa397cb7ee2945af733702eb650527f4e8c867ce6bc92f7',
        '77ee48538f8e7a0eeff4d9c2ee9ec1e8f1eb07f9c196c7397768e5d8600d3c24')
    assemble(current, lp, artifacts, dest, ROTATION,
             [(WORKER, worker, 'vendor_file'), (SERVICE, service, 'system_lib_file')],
             'optical.json', executables=(WORKER,))


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
