"""Generate isolated candidate HDF files only. Never patch or mount images.

The verified baseline has a sample service factory. These files describe
the missing host, not a deployable authentication implementation.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
if __package__ in ('', None):
    sys.path.insert(0, str(HERE.parents[2]))
from tools.fingerprint.hdi.audit_driver import audit, HOST, MODULE, SERVICE
from tools.gnss.hdi.configure import extend

HCB = 'hdf_default.hcb'
CFG = 'hdf_devhost.cfg'
BASE = ('0ea4c5c955f364edfd28bf7c5ae622cbdb81fbd50a902ffb4d8214f74f6c2a99',
        '64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814')
CAMERA = ('4c0f271244a6bcab36eedd35d5929a2377c8b8594eaa55e99578b99d20c0712d',
          'f641c41c02cfe3005a0a72bc8a6c8f905509de8e98695852a5db21a12c4aaa76')
USERIAM = '/system/profile/useriam.json'
FP_SA = 'libfingerprintauthservice.z.so'
PROXY = 'libfingerprint_auth_proxy_2.0.z.so'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def hashes(pair):
    return tuple(sha256(x).hexdigest() for x in pair)


def generate(system, vendor, hc, dest, sdk, debugfs, after_camera=None):
    report = audit(system, vendor, hc, sdk, debugfs)
    require((report['hcb_sha256'], report['cfg_sha256']) == BASE, 'unexpected HDF baseline')
    require(not any(report[key] for key in ['hcs_host', 'hcs_module', 'hcs_service', 'init_host']),
            'partial or duplicate fingerprint registration')

    def read(img, path):
        data = subprocess.check_output([debugfs, '-R', 'cat '+path, img], stderr=subprocess.DEVNULL)
        require(data, 'missing '+path)
        return data

    def account(path, fields):
        rows = read(system, path).decode().splitlines()
        return [row.split(':')[2:2+fields] for row in rows if row.startswith(HOST+':')]

    require(account('/system/etc/passwd', 2) == [['1115', '1115']] and
            account('/system/etc/group', 1) == [['1115']],
            'unexpected fingerprint host account')
    cfg = json.loads(read(system, '/system/etc/init/useriam.cfg'))
    require([s['path'] for s in cfg['services'] if s['name'] == 'useriam'] ==
            [['/system/bin/sa_main', USERIAM]], 'useriam startup mismatch')
    profile = json.loads(read(system, USERIAM))
    sas = [sa for sa in profile['systemability'] if sa['name'] == 943]
    require(profile['process'] == 'useriam' and len(sas) == 1 and sas[0]['libpath'] == FP_SA and
            sas[0]['run-on-create'] and PROXY in sas[0]['min_hdi_proxy_version'], 'missing UserIAM fingerprint SA')
    sa = read(system, '/system/lib64/'+FP_SA)
    require(sha256(sa).hexdigest() == '5d44c0992306bb28e3d7a005adbf3cb5ca04fadd794e71dfa53112d9b4ec7843'
            and SERVICE.encode()+b'\0' in sa and PROXY.encode()+b'\0' in sa, 'unverified SA linkage')
    require(sha256(read(vendor, '/bin/hdf_devhost')).hexdigest() ==
            'cd873ca2a75a67dd871e3d50098af7c8b49766b0d3aebba9cc7490cd5392ece8', 'unverified hdf_devhost')
    inputs = (read(vendor, '/etc/hdfconfig/'+HCB), read(vendor, '/etc/init/'+CFG))
    require(hashes(inputs) == BASE, 'changed baseline')
    if after_camera is not None:
        inputs = tuple((after_camera/name).read_bytes() for name in (HCB, CFG))
        require(hashes(inputs) == CAMERA, 'unknown camera host configuration')
    old = json.loads(inputs[1])
    index = len(old['services'])
    require(index == (12 if after_camera is not None else 11), 'host count mismatch')
    for number, item in enumerate(old['services']):
        require(item['path'][:5] == ['/vendor/bin/hdf_devhost', '-i', str(number), '-n', item['name']],
                'existing host numbering mismatch')
    for name in ('pin_auth', 'user_auth'):
        require((name+'_interface_service').encode()+b'\0' in inputs[0] and
                any(item['name'] == name+'_host' for item in old['services']), 'missing '+name+' host')
    host = dict(name=HOST, path=['/vendor/bin/hdf_devhost', '-i', str(index), '-n', HOST],
                uid=HOST, gid=[HOST], secon='u:r:'+HOST+':s0')
    out = extend(hc, *inputs, host=host, node='fingerprint_auth', fragment=HERE/'host.hcs')
    require(json.loads(out[1]) == dict(old, services=old['services']+[host]), 'changed existing services')
    require(all(out[0].count(value.encode()+b'\0') == 1 for value in (MODULE, SERVICE)),
            'invalid registration count')
    with TemporaryDirectory() as temp:
        wd = Path(temp)
        (wd/HCB).write_bytes(out[0])
        subprocess.run([hc.resolve(), '-d', HCB], cwd=wd, check=True)
        hcs = (wd/'hdf_default.d.hcs').read_text().replace('0xFFFFFFFFFFFFFFF8', '-8')
        (wd/'candidate.hcs').write_text(hcs)
        subprocess.run([hc.resolve(), 'candidate.hcs'], cwd=wd, check=True)
        require((wd/'candidate.hcb').read_bytes() == out[0], 'candidate HCB round trip mismatch')
    manifest = dict(mode='offline-only', deployable=False, host=host, service=SERVICE, module=MODULE,
                    sa_id=943, uid=1115, gid=1115, input_sha256=dict(zip((HCB, CFG), hashes(inputs))),
                    output_sha256=dict(zip((HCB, CFG), hashes(out))), baseline=report,
                    blockers=['sample executor factory in vendor', 'no trusted UserAuth executor identity',
                              'the isolated root-only helper cannot run as the HDF host',
                              'no HAT and signed UserAuth result integration'])
    dest.mkdir(exist_ok=False)
    (dest/HCB).write_bytes(out[0])
    (dest/CFG).write_bytes(out[1])
    (dest/'hdf_default.d.hcs').write_text(hcs)
    (dest/'candidate.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('system', 'vendor', 'hc', 'dest'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--after-camera', type=Path)
    parser.add_argument('--sdk', type=Path, default=os.getenv('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native'))
    parser.add_argument('--debugfs', default=os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'))
    print(json.dumps(generate(**vars(parser.parse_args())), sort_keys=True))
