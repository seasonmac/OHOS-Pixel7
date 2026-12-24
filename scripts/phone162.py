#!/usr/bin/env python3
"""Build the A-slot panther image set from pinned, private phone inputs."""
import argparse
import io
import zipfile
import xml.etree.ElementTree as ET
import pixel_reclaim
import pixel_mali
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'baselines'
VERSION = '6.1.162-android14-11-panther-ohos61'
PARTS = ['system', 'vendor', 'system_dlkm', 'vendor_dlkm']
BLOCK = 4096
SHA = hashlib.sha256
READER = runpy.run_path(str(ROOT/'scripts/import-modules.py'))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read_hashes(path):
    return {line.split()[1]: line.split()[0] for line in path.read_text().splitlines()}


def tool(command, *args, **kwargs):
    return sp.check_output([command, *args], stderr=sp.PIPE, **kwargs)


def check_kernel(k, expected):
    hashes = read_hashes(k/'SHA256SUMS')
    for name in ['Image.lz4', 'Module.symvers', 'kernel.release', 'panther.config',
                 'rfkill.ko', 'signing_key.x509']:
        require(digest(k/name) == hashes[name], name)
    require(hashes['panther.config'] == digest(ROOT/'kernel/panther.config'), 'config')
    require(hashes['Module.symvers'] == expected['Module.symvers'], 'kernel ABI')
    require((k/'kernel.release').read_text().strip() == VERSION, 'kernel.release')
    raw = tool('lz4', '-dc', k/'Image.lz4')
    require(b'Linux version ' + VERSION.encode() + b' ' in raw, 'kernel banner')
    cert = (k/'signing_key.x509').read_bytes()
    require(len(cert) > 300 and cert in raw, 'certificate missing from kernel')
    mod = (k/'rfkill.ko').read_bytes()
    marker = b'~Module signature appended~\n'
    require(mod.endswith(marker) and b'vermagic=' + VERSION.encode() + b' ' in mod, 'rfkill')
    end = len(mod) - len(marker) - 12
    size, = struct.unpack_from('>I', mod, end+8)
    require(0 < size < end, 'bad signature size')
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/'cert').write_bytes(tool('openssl', 'x509', '-inform', 'DER', '-in', k/'signing_key.x509'))
        (d/'payload').write_bytes(mod[:end-size])
        tool('openssl', 'cms', '-verify', '-binary', '-inform', 'DER', '-noverify',
             '-certfile', d/'cert', '-nointern', '-content', d/'payload', input=mod[end-size:end])
    return hashes


def avb(image, name):
    # Only the pinned unsigned v4 boot format with a single SHA-256 descriptor.
    n, offset, size = struct.unpack_from('>QQQ', image, len(image)-52)
    require(image[:8] == b'ANDROID!' and image[-64:-60] == b'AVBf' and
            n == offset and size == 512 and n+size <= len(image)-64, name)
    meta = image[n:n+size]
    length = struct.unpack_from('>Q', meta, 104)[0]
    desc = meta[256:256+length]
    pos = 132 + len(name)
    require(meta[:4] == b'AVB0' and meta[28:32] == bytes(4) and
            struct.unpack_from('>QQQ', desc) == (2, length-16, n) and
            desc[24:31] == b'sha256\0' and desc[132:pos] == name.encode() and
            struct.unpack_from('>III', desc, 56) == (len(name), 32, 32), 'descriptor '+name)
    require(SHA(desc[pos:pos+32]+image[:n]).digest() == desc[pos+32:pos+64], 'digest '+name)
    return n, desc


def replace_payload(old, name, payload):
    n, _ = avb(old, name)
    body = bytearray(old[:BLOCK]+payload)
    struct.pack_into('<I', body, 8 if name == 'boot' else 12, len(payload))
    body.extend(bytes(-len(body) % BLOCK))
    size = len(body)
    require(size <= len(old)-65536, name+' overflow')
    footer = bytearray(old[-64:])
    meta = bytearray(old[n:n+512])
    struct.pack_into('>QQ', footer, 12, size, size)
    struct.pack_into('>Q', meta, 272, size)
    salt = 256+132+len(name)
    meta[salt+32:salt+64] = SHA(meta[salt:salt+32]+body).digest()
    return body + meta + bytes(len(old)-size-576) + footer


def boot_images(src, out, kernel, fragment):
    old = (src/'boot.img').read_bytes()
    require(fragment.encode() in old[44:1580], 'kernel partition offsets')
    (out/'boot.img').write_bytes(replace_payload(old, 'boot', kernel))
    original = src/'init_boot.img'
    cpio = pixel_reclaim.ramdisk(READER, READER['ramdisk'](original))
    packed = tool('lz4', '-l', '-12', '-c', input=cpio)
    init = out/'init_boot.img'
    init.write_bytes(replace_payload(original.read_bytes(), 'init_boot', packed))
    require(READER['ramdisk'](init) == cpio, 'init_boot readback')
    _, first = avb((out/'boot.img').read_bytes(), 'boot')
    _, second = avb((out/'init_boot.img').read_bytes(), 'init_boot')
    vb = bytearray((src/'vbmeta.img').read_bytes())
    require(vb[:4] == b'AVB0' and vb[28:32] == bytes(4) and
            struct.unpack_from('>QQ', vb, 96) == (0, len(first+second)), 'vbmeta layout')
    vb[256:256+len(first+second)] = first + second
    (out/'vbmeta.img').write_bytes(vb)


def developer_cmdline(header, config):
    """Match DSMM user-mode selection to the vendor boot job, never to host state."""
    key = 'const.security.developermode.state'
    jobs = json.loads(config)['jobs']
    settings = [(job['name'], cmd.split()) for job in jobs for cmd in job.get('cmds', [])
                if cmd.split()[:2] == ['setparam', key]]
    require(len(settings) == 1 and settings[0][0] == 'boot', 'ambiguous developer setting')
    fields = settings[0][1]
    require(len(fields) == 3 and fields[2] in ('true', 'false'), 'invalid developer setting')
    require(len(header) == 1536, 'boot v4 command line size')
    cmd = header.rstrip(b'\0')
    require(b'\0' not in cmd and b'hardware=panther' in cmd.split(), 'unexpected boot cmdline')
    # DSMM uses substring searches, so also refuse prefixed/duplicate options.
    require(b'buildvariant=' not in cmd and b'developer_mode=' not in cmd and b'--' not in cmd.split(),
            'conflicting kernel parameters')
    state = fields[2] == 'true'
    cmd += b' buildvariant=user developer_mode=' + (b'1' if state else b'0')
    require(len(cmd) < len(header), 'boot cmdline overflow')
    return cmd.ljust(len(header), b'\0'), state


def bind_developer_mode(boot, vbmeta, config):
    size, desc = avb(boot, 'boot')
    require(struct.unpack_from('<I', boot, 40)[0] == 4, 'expected boot v4')
    require(vbmeta[:4] == b'AVB0' and vbmeta[28:32] == bytes(4) and
            struct.unpack_from('>QQ', vbmeta, 96) == (0, 408) and
            vbmeta[256:256+len(desc)] == desc and len(desc) == 200,
            'expected paired phone162 boot and vbmeta')
    updated = bytearray(boot)
    updated[44:1580], state = developer_cmdline(boot[44:1580], config)
    # The existing boot descriptor was verified above. Preserve kernel, salt,
    # partition geometry and init_boot descriptor byte for byte.
    salt = size + 256 + 132 + len('boot')
    updated[salt+32:salt+64] = SHA(updated[salt:salt+32]+updated[:size]).digest()
    _, new_desc = avb(updated, 'boot')
    paired = bytearray(vbmeta)
    paired[256:256+len(desc)] = new_desc
    return updated, paired, state


def geometry(data):
    require(len(data) == 405504 and data[4096:8192] == data[8192:12288], 'geometry copies')
    require(len({data[i:i+65536] for i in range(12288, len(data), 65536)}) == 1, 'LP slots')
    header = data[12288:12416]
    require(struct.unpack_from('<IHHI', header) == (0x414c5030, 10, 0, 128), 'LP version')
    require(SHA(header[:12]+bytes(32)+header[44:]).digest() == header[12:44], 'LP header')
    tables = data[12416:12416+struct.unpack_from('<I', header, 44)[0]]
    require(SHA(tables).digest() == header[48:80], 'LP tables')
    po, count, ps, eo, ec, es, _, _, _, dev, _, _ = struct.unpack_from('<12I', header, 80)
    require((count, ps, ec, es) == (4, 52, 4, 24), 'LP entries')
    total, = struct.unpack_from('<Q', tables, dev+16)
    cursor = len(data)//512
    layout = {}
    for i, part in enumerate(PARTS):
        name, index, num = struct.unpack_from('<36s4xII', tables, po+i*ps)
        sectors, typ, start, source = struct.unpack_from('<QIQI', tables, eo+index*es)
        require(name.rstrip(b'\0').decode() == part+'_a' and num == 1 and typ == source == 0
                and start == cursor and sectors % 8 == 0 and sectors > 0, 'LP extent '+part)
        layout[part+'_a'] = dict(offset_sectors=start, length_sectors=sectors,
            extents=[dict(offset=start, length=sectors)], cmdline_value=f'{start},{sectors}')
        cursor += sectors
    require(cursor*512 <= total and total == 8531214336, 'super capacity')
    fragment = ' '.join('ohos.super.'+n+'='+e['cmdline_value'] for n, e in layout.items())
    return dict(geometry=layout, metadata_version='10.0', cmdline_fragment=fragment, size=total)


def super_image(out, data, geo):
    # Emit Android sparse v1 with explicit zero fills inside the four logical partitions.
    path = out/'super.img'
    blocks = geo['size']//BLOCK
    with path.open('wb') as f:
        f.seek(28)
        count = 0

        def chunk(kind, num, payload):
            nonlocal count
            f.write(struct.pack('<HHII', kind, 0, num, len(payload)+12))
            f.write(payload)
            count += 1

        chunk(0xcac1, len(data)//BLOCK, data)
        used = len(data)//BLOCK
        for part in PARTS:
            path_in = out/(part+'.img')
            require(path_in.stat().st_size == geo['geometry'][part+'_a']['length_sectors']*512, part)
            with path_in.open('rb') as fp:
                while buf := fp.read(1024*1024):
                    num = len(buf)//BLOCK
                    used += num
                    if buf.count(0) == len(buf):
                        chunk(0xcac2, num, bytes(4))
                    else:
                        chunk(0xcac1, num, buf)
        chunk(0xcac3, blocks-used, b'')
        f.seek(0)
        f.write(struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLOCK, blocks, count, 0))
    with path.open('rb') as f:
        header = struct.unpack('<I4H4I', f.read(28))
        require(header[:7] == (0xed26ff3a, 1, 0, 28, 12, BLOCK, blocks), 'sparse format')
        require(f.read(12) == struct.pack('<HHII', 0xcac1, 0, len(data)//BLOCK, len(data)+12)
                and f.read(len(data)) == data, 'sparse metadata')
        chunks = 2
        for part in PARTS:
            left = geo['geometry'][part+'_a']['length_sectors']*512
            h = SHA()
            while left:
                kind, _, num, size = struct.unpack('<HHII', f.read(12))
                require(0 < num*BLOCK <= left and kind in (0xcac1, 0xcac2), 'chunk')
                payload = f.read(size-12)
                buf = payload if kind == 0xcac1 else payload*(num*BLOCK//4)
                require(len(buf) == num*BLOCK, 'chunk size')
                left -= len(buf)
                h.update(buf)
                chunks += 1
            require(h.hexdigest() == digest(out/(part+'.img')), 'super readback '+part)
        require(f.read() == struct.pack('<HHII', 0xcac3, 0, blocks-used, 12)
                and header[7] == chunks, 'sparse end')


def install_mali(img):
    path = '/modules/mali_kbase.ko'
    before = tool('debugfs', '-R', 'cat '+path, img)
    fixed = pixel_mali.adapt(before)
    stat = tool('debugfs', '-R', 'stat '+path, img)
    require(b'u:object_r:vendor_file:s0' in stat and b'Links: 1 ' in stat, 'mali inode')
    # This is a sparse file. Map the single changed instruction, not the list
    # of allocated blocks, which omits holes in the file.
    offset = pixel_reclaim.sections(before)[b'.text'][0] + pixel_mali.SITE
    logical, within = divmod(offset, BLOCK)
    block = int(tool('debugfs', '-R', f'bmap {path} {logical}', img))
    require(0 < block < img.stat().st_size // BLOCK and within <= BLOCK - 4, 'CSF block')
    with img.open('r+b') as f:
        addr = block * BLOCK + within
        f.seek(addr)
        require(f.read(4) == before[offset:offset+4], 'CSF image offset')
        f.seek(addr)
        f.write(fixed[offset:offset+4])
    require(tool('debugfs', '-R', 'cat '+path, img) == fixed, 'CSF readback')


def filesystem(src, out, name, module):
    # Copy allocated blocks only. Never modify the input or the mounted device.
    img = out/(name+'.img')
    tool('e2fsck', '-fn', src/img.name)
    tool('e2image', '-ra', src/img.name, img)
    if name == 'vendor':
        install_mali(img)
        # Keep ownership, inode and SELinux xattr of the deployed signed module.
        path = '/modules/rfkill.ko'
        blocks = list(map(int, tool('debugfs', '-R', 'blocks '+path, img).split()))
        info = tool('debugfs', '-R', 'stat '+path, img)
        require(b'u:object_r:vendor_file:s0' in info and b'Links: 1 ' in info, 'rfkill inode')
        payload = module.read_bytes()
        require(len(blocks) == 106 and blocks == list(range(blocks[0], blocks[0]+106))
                and 105*BLOCK < len(payload) <= 106*BLOCK, 'rfkill layout changed')
        with img.open('r+b') as f:
            f.seek(blocks[0]*BLOCK)
            f.write(payload.ljust(len(blocks)*BLOCK, bytes(1)))
        tool('debugfs', '-w', '-R', f'sif {path} size {len(payload)}', img)
        require(tool('debugfs', '-R', 'cat '+path, img) == payload, 'rfkill readback')
    rc = sp.run(['e2fsck', '-pf', img], stdout=sp.PIPE).returncode
    require(rc in (0, 1), 'filesystem check '+name)
    tool('e2fsck', '-fn', img)
    require(b'Filesystem state:         clean' in tool('dumpe2fs', '-h', img), 'unclean '+name)


def versions(elf):
    require(elf[:6] == b'\x7fELF\x02\x01', 'module format')
    table, = struct.unpack_from('<Q', elf, 40)
    size, count, names = struct.unpack_from('<HHH', elf, 58)

    def section(i):
        off, length = struct.unpack_from('<QQ', elf, table+size*i+24)
        return elf[off:off+length]

    strings = section(names)
    for i in range(count):
        key, = struct.unpack_from('<I', elf, table+size*i)
        if strings[key:].startswith(b'__versions\0'):
            return {s.rstrip(b'\0').decode(): c for c, s in struct.iter_unpack('<Q56s', section(i))}
    raise ValueError('missing symbol CRC table')


def check_drivers(out, k, *, extra_modules=None):
    modules = dict(READER['modules'](READER['ramdisk'](out/'init_boot.img')))
    pixel_reclaim.verify_layout(modules['vh_sched.ko'], modules['pixel_stat_mm.ko'])
    require(len(modules) == 81, 'early modules')
    info = {}
    syms = {x[1]: int(x[0], 16) for x in map(str.split, (k/'Module.symvers').read_text().splitlines())}
    with tempfile.TemporaryDirectory() as tmp:
        tool('debugfs', '-R', 'rdump /modules .', out/'vendor.img', cwd=tmp)
        vendor = {p.name: p.read_bytes() for p in (Path(tmp)/'modules').glob('*.ko')}
    extra_modules = extra_modules or {}
    for name, expected in extra_modules.items():
        require(name in vendor and SHA(vendor[name]).hexdigest() == expected, 'unexpected module '+name)
    require(len(vendor) == 49 + len(extra_modules) and not modules.keys() & vendor.keys(), 'vendor modules')
    require(SHA(vendor['mali_kbase.ko']).hexdigest() == pixel_mali.FIXED, 'CSF module')
    modules.update(vendor)
    names = {name[:-3].replace('-', '_') for name in modules}
    require(names == set((BASE/'phone162.modules').read_text().split()) | {n[:-3].replace('-', '_') for n in extra_modules}, 'loaded module set')
    exports = {name.decode() for data in modules.values()
               for name in re.findall(rb'__ksymtab_([a-zA-Z_][a-zA-Z0-9_]*)\0', data)}
    for name, data in sorted(modules.items()):
        imports = versions(data)
        for key, crc in imports.items():
            require(key in syms or key in exports, f"unresolved {name} {key}")
            require(syms.setdefault(key, crc) == crc, f'ABI conflict {name} {key}')
        info[name] = dict(source='vendor' if name in vendor else 'init_boot',
                          sha256=SHA(data).hexdigest(), imports=len(imports),
                          vermagic=re.search(rb'vermagic=([^ ]+)', data)[1].decode())
    return info


def check_installed(src, out, k):
    info = check_drivers(out, k)
    files = {}
    validated = read_hashes(BASE/'phone162-system.sha256')
    for part, paths in {
        'system': ['/system/lib64/lib'+n+'.z.so' for n in
                   ('sensor_service', 'dhcp_client', 'time_system_ability', 'hidumper_client')]
                  + ['/system/etc/ueventd.config'] + list(validated),
        'vendor': ['/etc/init.panther.cfg', '/etc/init.panther.usb.cfg'] +
                  ['/'+n for n in read_hashes(BASE/'panther-usf.sha256')]
    }.items():
        for name in paths:
            data = tool('debugfs', '-R', 'cat '+name, out/(part+'.img'))
            require(data and data == tool('debugfs', '-R', 'cat '+name, src/(part+'.img')), name)
            if name.startswith('/bin/panther_usf/'):
                require(b'Mode:  0755' in tool('debugfs', '-R', 'stat '+name, out/'vendor.img'), name)
            files[part+':'+name] = SHA(data).hexdigest()
            if name == '/system/lib64/libmemmgrservice.z.so':
                require(b'publish SA successed' in data and b'ReclaimStrategyManager init failed' not in data,
                        'panther MemMgr requires standard memcg')
            if name == '/system/etc/ressched/res_sched_plugin_switch.xml':
                plugins = ET.fromstring(data).findall("./plugin[@libpath='libbgtaskmgr_service.z.so']")
                require(len(plugins) == 1 and plugins[0].get('switch') == '1', 'background task plugin')
            if name == '/system/lib64/librender_service.z.so':
                require(b'Raster buffer acquire fence wait failed' in data and b'Panther143' in data,
                        'panther raster and video composition')
            if name == '/system/lib64/platformsdk/libdhcp_utils.z.so':
                require(b'ARP using current station address' in data, 'bound station ARP sender')
            if name == '/system/bin/init':
                require(b'lib64/seccomp/lib%s_filter.z.so' in data, '64-bit seccomp path')
            if name.endswith('/Media_Library_Ext.hap'):
                lib = 'libmedialibrary_data_extension.z.so'
                with zipfile.ZipFile(io.BytesIO(data)) as hap:
                    embedded = hap.read('libs/arm64-v8a/'+lib)
                require(SHA(embedded).hexdigest() == validated['/system/lib64/'+lib], 'media HAP DSO')
    for name, h in validated.items():
        require(files['system:'+name] == h, 'system component '+name)
    for name, h in read_hashes(BASE/'panther-usf.sha256').items():
        require(files['vendor:/'+name] == h, name)
    return dict(drivers=info, files=files)


def build(src, k, out, p0=None, roots=None, comparison=None, dev_rs_sha256=None, sync_developer_mode=False):
    expected = read_hashes(BASE/'phone162.sha256')
    if roots is not None:
        for image in ('system.img','vendor.img'):
            del expected[image]
    for name, h in expected.items():
        require(digest(src/name) == h, 'unrecognized input '+name)
    kernel = check_kernel(k, expected)
    data = (src/'lp.bin').read_bytes()
    geo = geometry(data)
    for name, h in expected.items():
        if name.endswith('.img') and name not in ('system.img','vendor.img','boot.img','init_boot.img','vbmeta.img'):
            shutil.copyfile(src/name, out/name)
            require(digest(out/name) == h, name)
    boot_images(src, out, (k/'Image.lz4').read_bytes(), geo['cmdline_fragment'])
    if roots is None:
        for part in ('system','vendor'):
            filesystem(src, out, part, k/'rfkill.ko')
        report = check_installed(src, out, k)
    else:
        from collections import Counter
        import p0_filesystem
        records = p0_filesystem.assemble(out, *roots, k/'rfkill.ko', comparison=comparison,
                                         dev_rs_sha256=dev_rs_sha256)
        report = dict(drivers=check_drivers(out, k), layout=digest(p0_filesystem.LAYOUT),
                      origins=Counter(v['origin'] for v in records.values()),
                      matches=Counter(v['status'] for v in records.values()),
                      provenance='provenance.json', device_tested=False, comparison_only=comparison is not None)
    if p0 is not None:
        import phone_p0
        report['reference_files_before_overlay'] = report.pop('files')
        report['p0'] = phone_p0.assemble(out, k/'rfkill.ko', p0, read_hashes(BASE/'phone-p0.sha256'))
        report['files'] = {name: value for name, value in report['reference_files_before_overlay'].items()}
        for name, value in report['p0']['overlay'].items():
            key = 'system:/'+name if name.startswith('system/') else 'vendor:'+name[6:]
            report['files'][key] = value
    if sync_developer_mode:
        cfg = tool('debugfs', '-R', 'cat /etc/init.panther.cfg', out/'vendor.img')
        boot, vbmeta, state = bind_developer_mode((out/'boot.img').read_bytes(),
                                                 (out/'vbmeta.img').read_bytes(), cfg)
        (out/'boot.img').write_bytes(boot)
        (out/'vbmeta.img').write_bytes(vbmeta)
        report['dsmm'] = dict(buildvariant='user', developer_mode=state, config_sha256=SHA(cfg).hexdigest())
    super_image(out, data, geo)
    report.update(product='panther', kernel=VERSION, kernel_artifacts=kernel,
                  port_commit=tool('git', '-C', ROOT, 'rev-parse', 'HEAD').decode().strip(),
                  inputs=expected, release_status='development-offline-only',
                  avb='NONE', slot='a', userdata='empty usf53 build image')
    for name, doc in [('phone162.json',report), ('super-geometry.json',geo)]:
        (out/name).write_text(json.dumps(doc, sort_keys=True, indent=2)+'\n')
    lines = [digest(f)+'  '+f.name+'\n' for f in sorted(out.iterdir())]
    (out/'SHA256SUMS').write_text(''.join(lines))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--build-id', required=True)
    parser.add_argument('--inputs', type=Path, default=ROOT/'.build/inputs/phone162')
    parser.add_argument('--kernel-artifacts', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--p0-reference', type=Path)
    mode.add_argument('--p0-files', nargs=3, type=Path, metavar=('PACKAGES','COMPONENTS','PINNED'))
    parser.add_argument('--p0-comparison', type=Path)
    parser.add_argument('--dev-rs-sha256', help='Use a specific rebuilt RenderService in development images')
    parser.add_argument('--sync-developer-mode', action='store_true',
                        help='Match kernel DSMM to the generated vendor boot configuration')
    args = parser.parse_args()
    if args.dev_rs_sha256 is not None and not args.p0_files:
        parser.error('--dev-rs-sha256 requires --p0-files')
    if args.p0_comparison and not args.p0_files:
        parser.error('--p0-comparison requires --p0-files')
    require(re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]*', args.build_id), 'invalid build id')
    src = args.inputs.resolve()
    require((src/'lp.bin').is_file(), 'prepare private phone162 inputs first')
    dest = ROOT/'out'/args.build_id
    dest.mkdir(parents=True, exist_ok=False)
    k = args.kernel_artifacts
    if not k and not args.p0_files and args.p0_reference is None and (ROOT/'.build/inputs/phone162-kernel').is_dir():
        k = ROOT/'.build/inputs/phone162-kernel'
    if not k:
        with (dest/'kernel.log').open('w') as log:
            sp.run([ROOT/'scripts/build-panther-kernel.sh'], check=True, stdout=log, stderr=sp.STDOUT)
        k = Path((dest/'kernel.log').read_text().split('Kernel artifacts: ')[-1].strip())
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        out = Path(tmp)/'images'
        out.mkdir()
        build(src, k.resolve(), out, args.p0_reference.resolve() if args.p0_reference else None,
              [p.resolve() for p in args.p0_files] if args.p0_files else None, args.p0_comparison,
              args.dev_rs_sha256, args.sync_developer_mode)
        out.rename(dest/'images')
    print('Verified 6.1.162 development images', dest/'images')


if __name__ == '__main__':
    main()
