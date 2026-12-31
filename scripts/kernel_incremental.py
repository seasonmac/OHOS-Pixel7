"""Offline-only boot, vbmeta and super pair for the RenderService-updated panther."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from phone162 import (BASE, BLOCK, PARTS, SHA, avb, bind_developer_mode, check_drivers,
                      check_kernel, digest, geometry, read_hashes, replace_payload,
                      require, super_image, tool)
from rs_incremental import BASE as RS_INPUTS, require_hash

READBACK = {
    'boot.img': '028a7d11a4057c71347ed9d3e942442d115cb9a57f8185ed426b6acf9a402eed',
    'vbmeta.img': 'c8b9b88053e6b3ea80d18bc2ac5b4f2f488f7c63afdbaafebbdc6a7a1caa27e8',
    'init_boot.img': '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1',
}
CURRENT = {**RS_INPUTS, 'system.img': '24cbdcbea97dbeaa1d9939a2f73eb5375002c9be898c61f6eb6af8013966c467',
           'super.img': 'b177356d547abc44497ba4b146a4d40e1a08101350da0ac739e471156a4fcb6b'}
RFKILL = '/modules/rfkill.ko'
OLD_MODULE = '217a0e650ca1ff23b0ae00c25e37e614fba44b732c9378dc2dc12c48ed17fb53'


RULES = '/system/etc/ueventd.config'
NODE = b'/dev/code_sign 0660 0 3060'


def with_node(rules):
    require(b'/dev/code_sign' not in rules and rules.count(b'/dev/access_token_id ') == 1,
            'unexpected uevent configuration')
    payload = rules + (b'' if rules.endswith(b'\n') else b'\n') + NODE + b'\n'
    require(len(payload) <= BLOCK, 'uevent inode overflow')
    return payload


def add_node(img):
    tool('e2fsck', '-fn', img)
    rules = tool('debugfs', '-R', 'cat '+RULES, img)
    require(SHA(rules).hexdigest() == '5faa3239ff0539cd3bc2b1fa1201fb485b19158cb19419d3d350632a15bbd840',
            'unexpected ueventd rules')
    group = tool('debugfs', '-R', 'cat /system/etc/group', img)
    require(b'installs:x:3060:' in group.splitlines(), 'installs group')
    payload = with_node(rules)
    block, = map(int, tool('debugfs', '-R', 'blocks '+RULES, img).split())
    require(block == 79420, 'uevent extent drift')
    with img.open('r+b') as f:
        f.seek(block*BLOCK)
        require(f.read(len(rules)) == rules, 'uevent block content')
        f.seek(block*BLOCK)
        f.write(payload.ljust(BLOCK, b'\0'))
    tool('debugfs', '-w', '-R', f'sif {RULES} size {len(payload)}', img)
    require(tool('debugfs', '-R', 'cat '+RULES, img) == payload, 'uevent readback')
    stat = tool('debugfs', '-R', 'stat '+RULES, img)
    for field in (b'Inode: 1568 ', b'Mode:  0644 ', b'Links: 1 ', b'u:object_r:system_file:s0'):
        require(field in stat, 'uevent metadata')
    tool('e2fsck', '-fn', img)
    return SHA(payload).hexdigest()


def replace_module(img, module):
    # This pinned ext4 inode has a hole at logical block 84. Check every mapping
    # before writing. No new allocations, ownership or SELinux changes.
    tool('e2fsck', '-fn', img)
    old = tool('debugfs', '-R', 'cat '+RFKILL, img)
    require(SHA(old).hexdigest() == OLD_MODULE, 'unexpected deployed rfkill')
    data = module.read_bytes()
    require(105*BLOCK < len(data) <= 106*BLOCK and not any(data[84*BLOCK:85*BLOCK]),
            'rfkill does not fit the sparse inode')
    mapping = [int(tool('debugfs', '-R', f'bmap {RFKILL} {i}', img)) for i in range(106)]
    require(mapping == [*range(17654, 17738), 0, *range(17738, 17759)], 'rfkill extent drift')
    with img.open('r+b') as f:
        for i, block in enumerate(mapping):
            if block:
                f.seek(block*BLOCK)
                f.write(data[i*BLOCK:(i+1)*BLOCK].ljust(BLOCK, b'\0'))
    tool('debugfs', '-w', '-R', f'sif {RFKILL} size {len(data)}', img)
    require(tool('debugfs', '-R', 'cat '+RFKILL, img) == data, 'rfkill readback')
    stat = tool('debugfs', '-R', 'stat '+RFKILL, img)
    for field in (b'Inode: 370 ', b'Mode:  0644 ', b'Links: 1 ', b'u:object_r:vendor_file:s0'):
        require(field in stat, 'rfkill metadata')
    tool('e2fsck', '-fn', img)


def pair_boot(readback, out, kernel, fragment):
    boot, vb, init = [(readback/name).read_bytes() for name in READBACK]
    _, first = avb(boot, 'boot')
    _, second = avb(init, 'init_boot')
    require(vb[256:664] == first + second, 'readback pair')
    require(fragment.encode() in boot[44:1580], 'super geometry')
    new = replace_payload(boot, 'boot', kernel)
    _, desc = avb(new, 'boot')
    config = tool('debugfs', '-R', 'cat /etc/init.panther.cfg', out/'vendor.img')
    new, paired, state = bind_developer_mode(new, vb[:256]+desc+vb[456:], config)
    require(state and new[BLOCK:BLOCK+len(kernel)] == kernel, 'developer kernel')
    (out/'boot.img').write_bytes(new)
    (out/'vbmeta.img').write_bytes(paired)
    stored = (out/'boot.img').read_bytes()
    require((out/'vbmeta.img').read_bytes()[256:664] == avb(stored, 'boot')[1]+second,
            'candidate descriptors')


def build(readback, current, lp, artifacts, dest):
    for name, sha in READBACK.items():
        require_hash(readback/name, sha)
    for name, sha in CURRENT.items():
        require_hash(lp if name == 'lp.bin' else current/name, sha)
    hashes = check_kernel(artifacts, read_hashes(BASE/'phone162.sha256'))
    data = lp.read_bytes()
    geo = geometry(data)
    require(not dest.exists() and not dest.is_symlink(), 'output already exists')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        rollback = work/'rollback'
        out = work/'candidate'
        rollback.mkdir()
        out.mkdir()
        for name in ('boot.img', 'vbmeta.img', 'super.img'):
            source = current if name == 'super.img' else readback
            shutil.copyfile(source/name, rollback/name)
            require_hash(rollback/name, {**CURRENT, **READBACK}[name])
        shutil.copyfile(readback/'init_boot.img', out/'init_boot.img')
        for part in PARTS:
            name = part+'.img'
            shutil.copyfile(current/name, out/name)
            require_hash(out/name, CURRENT[name])
        rules_hash = add_node(out/'system.img')
        replace_module(out/'vendor.img', artifacts/'rfkill.ko')
        pair_boot(readback, out, (artifacts/'Image.lz4').read_bytes(), geo['cmdline_fragment'])
        drivers = check_drivers(out.resolve(), artifacts)
        require(drivers['rfkill.ko']['sha256'] == hashes['rfkill.ko'], 'module pairing')
        super_image(out, data, geo)
        for folder in (out, rollback):
            lines = [digest(f)+'  '+f.name+'\n' for f in sorted(folder.glob('*.img'))]
            (folder/'SHA256SUMS').write_text(''.join(lines))
        report = dict(device_tested=False, rules_sha256=rules_hash, kernel=hashes, drivers=drivers,
                      unchanged_init_boot=READBACK['init_boot.img'], geometry=geo)
        (work/'verified.json').write_text(json.dumps(report, indent=2)+'\n')
        work.rename(dest)
    print(f'Offline pair verified with {len(drivers)} modules. Not cleared for flashing.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('readback', 'current', 'lp', 'artifacts', 'dest'):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
