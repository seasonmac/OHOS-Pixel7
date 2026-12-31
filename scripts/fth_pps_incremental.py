"""Add verified touch and PPS modules to hdr01 after boot. No device access."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from capture_incremental import assemble, require
from hdr_incremental import LINEAR
from lwis_incremental import CONFIG, configure
from nfc_incremental import CAMERA, COMBINED, MODULES
from rs_incremental import require_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.fingerprint import fth_check
from tools.gnss import pps_check

HDR = dict(LINEAR, **{
    'super.img': '71264656f431f78c5831bda9747f50a7d5871fba554f26aee9ba2b770e62c1d9',
    'system.img': 'b390f7c01e713b6604fe2b3ed19efc5cb2972660db6e77581e916b1221bf1e8b',
})
PPS = 'bbd_pps_gpio.ko'
ADDED = {**fth_check.MODULES, PPS: pps_check.PPS}
EXISTING = {**CAMERA, **{name: MODULES[name] for name in COMBINED}}


def startup(old):
    job, = [j for j in json.loads(old)['jobs'] if j.get('name') == 'param:panther_performance_ready']
    expected = ['insmod /vendor/modules/'+name for name in EXISTING]
    require(job['cmds'][-len(expected):] == expected, 'unexpected hdr01 peripheral order')
    return configure(old, ADDED)


def build(current, lp, artifacts, fth, pps, dest):
    symvers = artifacts/'Module.symvers'
    pps_check.check(pps, symvers)
    archive = BytesIO()
    with ZipFile(archive, 'w') as z:
        for name, expected in fth_check.MODULES.items():
            require_hash(fth/name, expected)
            z.write(fth/name, name)
    pair = fth_check.check(archive, current/'init_boot.img', symvers)
    modules = {**pair, PPS: pps.read_bytes()}
    changes = [(CONFIG, startup, 'vendor_etc_file')]
    for name, data in modules.items():
        changes.append(('/vendor/modules/'+name, lambda _, blob=data: blob, 'vendor_file'))
    assemble(current, lp, artifacts, dest, HDR, changes, 'fth-pps.json',
             extra_modules={**EXISTING, **ADDED})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('current', 'lp', 'artifacts', 'fth', 'pps', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
