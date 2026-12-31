"""Build an offline audio input trial from verified r2. No USB or partition writes."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

from phone162 import PARTS, SHA, check_drivers, check_kernel, BASE, digest, geometry, read_hashes, require, super_image, tool
from phone_p0 import install, inside
from rs_incremental import require_hash, BASE as STOCK

R2 = dict(STOCK, **{
    'system.img': 'ada64dfd2e470ec1816e5c303a7f504c83cbb90bb71fb0df0f89252eecce3512',
    'vendor.img': 'd407d3732a8a654fe7b9eeb3c8411af37ff0217a5bd9478af5dbdeb51c45aa0e',
    'init_boot.img': '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1',
})
POLICY = '/vendor/etc/audio/audio_policy_config.xml'
PORTS = '/vendor/etc/hdfconfig/audio_adapter.json'
RULES = '/system/etc/ueventd.config'
DRIVER = '/vendor/lib64/libaudio_capture_adapter.z.so'


def policy(raw):
    root = ET.fromstring(raw)
    primary, = root.findall("./adapters/adapter[@name='primary']")
    pipes = primary.find('pipes')
    devices = primary.find('devices')
    require([p.get('name') for p in pipes] == ['primary_output'] and
            [d.get('name') for d in devices] == ['Speaker_Out'], 'unexpected audio topology')
    pipe = ET.SubElement(pipes, 'pipe', name='primary_input', role='input')
    ET.SubElement(pipe, 'paProp', lib='libmodule-hdi-source.z.so', role='source', moduleName='Built_in_mic')
    ET.SubElement(ET.SubElement(pipe, 'streamProps'), 'streamProp', format='s16le', sampleRates='48000',
                  channelLayout='CH_LAYOUT_STEREO', bufferSize='3840', supportDevices='Builtin_Mic_In')
    ET.SubElement(devices, 'device', name='Builtin_Mic_In', type='DEVICE_TYPE_MIC', pin='PIN_IN_MIC',
                  role='input', supportPipes='primary_input')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def ports(raw):
    config = json.loads(raw)
    adapter, = config['adapters']
    require(adapter == dict(name='primary', portnum=1, port=[dict(dir='PORT_OUT', id=0, name='AOP')]),
            'unexpected HDI ports')
    adapter.update(portnum=2)
    adapter['port'].append(dict(dir='PORT_IN', id=0, name='AIP'))
    return json.dumps(config, indent=2).encode()


def permission(raw):
    require(b'/dev/snd/pcmC0D8c' not in raw and b'/dev/snd/pcmC0D5p 0660 root audio_host' in raw,
            'unexpected pcm rules')
    return raw.rstrip(b'\n') + b'\n/dev/snd/pcmC0D8c 0660 root audio_host\n'


def build(current, lp, artifacts, driver, expected, dest):
    require_hash(driver, expected)
    changes = [(POLICY, policy, 'vendor_etc_file'), (PORTS, ports, 'vendor_etc_file'),
               (RULES, permission, 'system_file'), (DRIVER, lambda _: driver.read_bytes(), 'vendor_lib_file')]
    assemble(current, lp, artifacts, dest, R2, changes, 'capture.json')


def assemble(current, lp, artifacts, dest, hashes, changes, manifest, *, executables=(), extra_modules=None):
    check_kernel(artifacts, read_hashes(BASE/'phone162.sha256'))
    for name, sha in hashes.items():
        require_hash(current/name if name != 'lp.bin' else lp, sha)
    require(not dest.exists() and not dest.is_symlink(), 'output exists')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        out = work/'images'
        out.mkdir()
        for name in [p+'.img' for p in PARTS] + ['init_boot.img']:
            shutil.copyfile(current/name, out/name)
            require_hash(out/name, hashes[name])
        additions = {'/vendor/modules/'+name for name in (extra_modules or {})}
        entries = {}
        for path, transform, label in changes:
            part = path.split('/')[1]
            old = tool('debugfs', '-R', 'cat '+inside(part, path), out/(part+'.img'))
            if path in additions:
                require(not old, 'module already exists '+path)
            new = transform(old)
            target = work/path[1:]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(new)
            entries[path] = dict(mode='0o100755' if path in executables else '0o100644', uid=0, gid=0, sha256=digest(target),
                                 label='u:object_r:'+label+':s0', before=SHA(old).hexdigest())
        for part in ('system','vendor'):
            img = out/(part+'.img')
            if any(path.startswith('/'+part+'/') for path in entries):
                install(img, part, work, entries, additions=additions)
            tool('e2fsck', '-fn', img)
            for path, item in entries.items():
                if not path.startswith('/'+part+'/'):
                    continue
                dst = inside(part,path)
                require(SHA(tool('debugfs','-R','cat '+dst,img)).hexdigest() == item['sha256'], path)
                info = tool('debugfs','-R','stat '+dst,img)
                require(item['label'].encode() in info and ('Mode:  '+item['mode'][-4:]).encode() in info and
                        b'User:     0   Group:     0' in info, 'metadata '+path)
        drivers = check_drivers(out.resolve(), artifacts, extra_modules=extra_modules)
        require(drivers['rfkill.ko']['sha256'] == digest(artifacts/'rfkill.ko'), 'rfkill')
        blob = lp.read_bytes()
        super_image(out, blob, geometry(blob))
        (out/'SHA256SUMS').write_text(''.join(digest(f)+'  '+f.name+'\n' for f in sorted(out.glob('*.img'))))
        (out/manifest).write_text(json.dumps(dict(entries=entries, device_tested=False), indent=2))
        out.rename(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('current','lp','artifacts','driver','dest'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--expected',required=True)
    build(**vars(parser.parse_args()))
