"""Offline P0 parity checks and explicit incremental overlay for phone162."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from phone_inventory import ICU

INVENTORY = '23e7a6de8c7e7375a4426f26d5bcfb2da8df46c75984e6a28c086429c319e8ef'
RFKILL = '/vendor/modules/rfkill.ko'
MEDIA_EMBEDDED = '2b4d6fe9ef82e088a25eba88b6b8e8190609a2eb13f515d0fd5a0938aa404e1f'


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory(file):
    raw = file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != INVENTORY:
        raise ValueError('unrecognized P0 device inventory')
    return json.loads(raw)['entries']


def inside(part, path):
    return (path[7:] or '/') if part == 'vendor' else path


def debug(img, commands, work, write=False):
    args = ['debugfs'] + (['-w'] if write else []) + ['-f', '-', str(img.resolve())]
    proc = subprocess.run(args, input='\n'.join(commands)+'\n', cwd=work, text=True,
                          capture_output=True, check=True)
    errors = [line for line in proc.stderr.splitlines() if not line.startswith('debugfs ')
              and 'Operation not permitted while changing ownership' not in line]
    if errors:
        raise ValueError(str(errors[:4]))
    return proc.stdout


def install(img, part, inputs, entries, *, additions=()):
    # Only accept paths in the pinned manifest. Never touch the original image.
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        commands = []
        for path, item in sorted(entries.items()):
            if not path.startswith('/'+part+'/') or path in (RFKILL, '/vendor/modules/mali_kbase.ko'):
                continue
            dst = inside(part, path)
            if path == '/system/etc/vulkan/icd.d':
                commands.append('mkdir '+dst)
            else:
                src = inputs / path[1:]
                if not src.is_file() or src.is_symlink():
                    continue
                if digest(src) != item.get('sha256'):
                    raise ValueError('wrong P0 payload '+path)
                name = 'file'+str(len(commands))
                (work/name).symlink_to(src.resolve())
                # New files have no inode in the original reference.
                if path not in NEW and path not in additions:
                    commands.append('rm '+dst)
                commands.append(f'write {name} {dst}')
            label = 'label'+str(len(commands))
            (work/label).write_bytes(item['label'].encode()+b'\x00')
            for key in ('mode','uid','gid'):
                value = item[key]
                if key == 'mode':
                    value = '0'+value[2:]
                commands.append(f'sif {dst} {key} {value}')
            commands.append(f'ea_set -f {label} {dst} security.selinux')
        debug(img, commands, work, True)
    subprocess.run(['e2fsck','-fn',img], check=True, capture_output=True)


NEW = {'/system/etc/vulkan/icd.d/panther.json','/system/etc/init/sa30d.cfg','/system/bin/sa30d',
       *('/system/lib64/lib'+name+'.so' for name in
         ('panther_mali','panther_egl','panther_icd','panther_abi','panther_vk','sa30_audio.z','sa30_qwen'))}


def verify(img, part, entries, module):
    expected = {p:i for p,i in entries.items() if p=='/'+part or p.startswith('/'+part+'/')}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/'vendor').mkdir()
        debug(img, ['rdump /system .' if part=='system' else 'rdump / vendor'], work)
        paths = {'/'+str(p.relative_to(work)) for p in (work/part).rglob('*')}
        paths.add('/'+part)
        if part == 'system':
            if digest(work/ICU[1:]) != '9972f926a86e7081502a9c5ff1cc14f6bd8088657dab4d5b59366a64e535f620':
                raise ValueError('ICU mount point')
            paths.remove(ICU)
        if paths != expected.keys():
            raise ValueError('unexpected filesystem paths '+str(sorted(paths ^ expected.keys())[:12]))
        out = debug(img, ['stat '+inside(part,p) for p in sorted(paths)], work)
        stats = out.split('debugfs: stat ')[1:]
        errors = []
        for path, info in zip(sorted(paths), stats, strict=True):
            item = expected[path]
            file = work/path[1:]
            if info.splitlines()[0] != inside(part,path):
                raise ValueError(path)
            if 'target' in item:
                if not file.is_symlink() or os.readlink(file) != item['target']:
                    errors.append((path,'link'))
            elif 'sha256' in item:
                h = digest(module) if path == RFKILL else item['sha256']
                if not stat.S_ISREG(file.lstat().st_mode) or digest(file) != h:
                    errors.append((path,'content'))
            elif not stat.S_ISDIR(file.lstat().st_mode):
                errors.append((path,'directory'))
            mode = re.search(r'Mode:\s+([0-7]+)',info)
            owner = re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)',info)
            label = re.search(r'security.selinux \(\d+\) = "([^"\\]+)',info)
            if not mode or int(mode[1],8) != int(item['mode'],8) & 0o7777:
                errors.append((path,'mode'))
            if not owner or tuple(map(int,owner.groups())) != (item['uid'], item['gid']):
                errors.append((path,'owner'))
            if not label and 'security.selinux (' in info:
                attr = debug(img,['ea_get '+inside(part,path)+' security.selinux'],work)
                label = re.search(r'security.selinux \(\d+\) = "([^"\\]+)',attr)
            if (label[1] if label else 'u:object_r:unlabeled:s0') != item['label']:
                errors.append((path,'label',label[1] if label else None,item['label']))
        if errors:
            raise ValueError(f'{len(errors)} mismatches: {errors[:12]}')
    return len(expected)


def validate_overlay(root, entries, manifest):
    actual = {f.relative_to(root).as_posix() for f in root.rglob('*') if not f.is_dir()}
    if actual != set(manifest):
        raise ValueError('P0 payload set '+str(sorted(actual ^ set(manifest))))
    for name, expected in manifest.items():
        path = root/name
        if (entries['/'+name]['sha256'] != expected or not path.is_file()
                or path.resolve() != path or digest(path) != expected):
            raise ValueError('P0 input mismatch '+name)


def assemble(out, module, root, manifest):
    import zipfile
    entries = inventory(root/'phone.json')
    overlay = root/'overlay'
    validate_overlay(overlay, entries, manifest)
    result = {}
    for part in ('system','vendor'):
        img = out/(part+'.img')
        install(img, part, overlay, entries)
        result[part] = verify(img, part, entries, module)
    with zipfile.ZipFile(overlay/'system/app/com.ohos.medialibrary.MediaLibraryData/Media_Library_Ext.hap') as z:
        embedded = hashlib.sha256(z.read('libs/arm64-v8a/libmedialibrary_data_extension.z.so')).hexdigest()
    if embedded != MEDIA_EMBEDDED:
        raise ValueError('media HAP payload drift')
    return dict(inventory=INVENTORY, verified_paths=result, overlay=manifest,
                runtime_mount=ICU, paired_rfkill=digest(module), device_rfkill=entries[RFKILL]['sha256'],
                media_hap_embedded=embedded, media_standalone=entries['/system/lib64/libmedialibrary_data_extension.z.so']['sha256'],
                source_rebuild=False, device_tested=False)
