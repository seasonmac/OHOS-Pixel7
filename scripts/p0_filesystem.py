"""Construct panther ext4 images without using a captured system or vendor filesystem."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from phone_p0 import debug, digest, RFKILL, verify
from phone_inventory import ICU

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT/'baselines/phone-p0-files.jsonl'
SPECS = {'system': ('/', 'c1112beb-9660-4929-9af1-8327d0e45964',524288,131072),
         'vendor': ('/vendor', '41d87e0a-4838-49a9-878a-bb803991151a',65535,65536)}


def load():
    result = {}
    for line in LAYOUT.read_text().splitlines():
        key, item = json.loads(line)
        part, path = key.split(':', 1)
        if (part not in SPECS or key in result or '..' in Path(path).parts or
                not re.fullmatch(r'/[A-Za-z0-9/_.+@:=,-]*',path)):
            raise ValueError(key)
        result[key] = item
    return result


def file_path(key):
    part, path = key.split(':',1)
    return path if part=='system' else '/vendor'+path


def normalized(data):
    """Ignore only the GNU build ID descriptor in an ELF64 little-endian file."""
    if not data.startswith(b'\x7fELF\x02\x01') or len(data)<64:
        return None
    start = struct.unpack_from('<Q',data,40)[0]
    size, count, strings = struct.unpack_from('<HHH',data,58)
    if size!=64 or not 0<strings<count or start+size*count>len(data):
        return None
    pos, length = struct.unpack_from('<QQ',data,start+strings*size+24)
    names = data[pos:pos+length]
    for i in range(count):
        hdr = start+i*size
        name, kind = struct.unpack_from('<II',data,hdr)
        if kind!=7 or not names.startswith(b'.note.gnu.build-id\0',name):
            continue
        off, total = struct.unpack_from('<QQ', data, hdr+24)
        if total not in (32,36,48) or off+total>len(data):
            return None
        if data[off:off+16]!=struct.pack('<III4s',4,total-16,3,b'GNU\0'):
            return None
        return hashlib.sha256(data[:off+16]+bytes(total-16)+data[off+total:]).hexdigest()
    return None


def stripped_identity(data):
    """Compare all other bytes when the final non-allocated debug section changes size."""
    if normalized(data) is None:
        return None
    start = struct.unpack_from('<Q',data,40)[0]
    _, count, strings = struct.unpack_from('<HHH',data,58)
    if start+64*count!=len(data) or strings>=count-1:
        return None
    pos, length = struct.unpack_from('<QQ',data,start+strings*64+24)
    names = data[pos:pos+length]
    last = len(data)-64
    name, kind, flags, addr, offset, size = struct.unpack_from('<IIQQQQ',data,last)
    if (not names.startswith(b'.gnu_debugdata\0',name) or kind!=1 or flags or addr
            or offset+size>start or start-offset-size>=8 or any(data[offset+size:start])
            or not data.startswith(b'\xfd7zXZ\0',offset)):
        return None
    ph = struct.unpack_from('<Q',data,32)[0]
    stride, total = struct.unpack_from('<HH',data,54)
    if not total or stride!=56 or ph+stride*total>offset:
        return None
    for i in range(total):
        at = ph+stride*i
        if struct.unpack_from('<Q',data,at+8)[0]+struct.unpack_from('<Q',data,at+32)[0]>offset:
            return None
    buf=bytearray(data)
    for i in range(count-1):
        at=start+i*64
        idx,typ=struct.unpack_from('<II',data,at)
        off,n=struct.unpack_from('<QQ',data,at+24)
        if typ!=8 and off+n>offset:
            return None
        if typ==7 and names.startswith(b'.note.gnu.build-id\0',idx):
            if n not in (32,36,48) or data[off:off+16]!=struct.pack('<III4s',4,n-16,3,b'GNU\0'):
                return None
            buf[off+16:off+n]=bytes(n-16)
    buf[40:48]=bytes(8)
    buf[last+32:last+40]=bytes(8)
    return hashlib.sha256(buf[:offset]+buf[start:]).hexdigest()


def compare_file(entry, src):
    if not src.is_file() or src.is_symlink():
        return 'missing', None
    actual = digest(src)
    if actual == entry['sha256']:
        return 'exact', actual
    if entry.get('normalized'):
        data = src.read_bytes()
        if normalized(data)==entry['normalized']:
            return 'build_id_only', actual
        if entry.get('stripped') and stripped_identity(data)==entry['stripped']:
            return 'debug_metadata_only', actual
    return 'different', actual


def plan(layout, packages, components, private, module):
    files, report = {}, {}
    board = ROOT/'device/board/google/panther/cfg'
    for key, entry in layout.items():
        if 'sha256' not in entry:
            continue
        path = file_path(key)[1:]
        config = ROOT/'ports/phone/config'/path
        if '/'+path == RFKILL:
            src, origin = module, 'paired_kernel_module'
        elif path=='vendor/etc/init.panther.usb.cfg':
            # Only the device's USB serial is supplied outside the repository.
            src, origin = private/path, 'product_config'
            if src.is_file():
                template = config.with_suffix('.cfg.in').read_bytes()
                pattern = re.escape(template).replace(re.escape(b'@USB_SERIAL@'), b'[A-Za-z0-9]+')
                if not re.fullmatch(pattern,src.read_bytes()) or digest(src)!=entry['sha256']:
                    raise ValueError('unexpected USB configuration')
        elif config.is_file():
            src, origin = config, 'product_config'
        elif entry['origin']=='base':
            src, origin = packages/path, 'package'
        elif path.startswith('vendor/etc/panther-') and (board/Path(path).name).is_file():
            src, origin = board/Path(path).name, 'board_config'
        elif (components/path).exists():
            src, origin = components/path, 'adaptation'
        else:
            # Prefer a rebuilt package if it matches. Record any use of external inputs.
            src, origin = packages/path, 'package'
            if compare_file(entry,src)[0] in ('missing','different') and (private/path).is_file():
                src, origin = private/path, 'pinned_input'
        status, actual = compare_file(entry,src)
        if origin=='paired_kernel_module' and actual:
            status = 'paired'
        if origin=='pinned_input' and actual != entry['sha256']:
            status = 'different'
        report[path] = dict(origin=origin, status=status, sha256=actual)
        if origin=='pinned_input':
            report[path]['package_status'], report[path]['package_sha256'] = compare_file(entry,packages/path)
        files[path] = src
    return files, report


def format_image(part, image, layout, files):
    label, uuid, blocks, inodes = SPECS[part]
    with image.open('xb') as out:
        out.truncate(blocks*4096)
    subprocess.run(['mke2fs','-q','-t','ext4','-O','none,ext_attr,resize_inode,dir_index,filetype,extent,64bit,flex_bg,sparse_super,large_file,huge_file,dir_nlink,extra_isize,metadata_csum',
                    '-I','256','-b','4096','-N',str(inodes),'-L',label,'-U',uuid,image,str(blocks)],check=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        commands = []
        for idx,(key,entry) in enumerate(sorted(layout.items())):
            owner, path = key.split(':',1)
            if owner!=part:
                continue
            if 'sha256' in entry:
                name = f'file{idx}'
                (work/name).symlink_to(files[file_path(key)[1:]].resolve())
                commands.append(f'write {name} {path}')
            elif 'target' in entry:
                target = entry['target']
                if not re.fullmatch(r'[A-Za-z0-9/_.+@:=,-]+',target):
                    raise ValueError(target)
                commands.append(f'symlink {path} {target}')
            elif path not in ('/', '/lost+found'):
                commands.append('mkdir '+path)
            for field in ('uid','gid','mode'):
                val = entry[field] if field!='mode' else '0'+entry[field][2:]
                commands.append(f'sif {path} {field} {val}')
            attrs = {}
            if entry['label']!='u:object_r:unlabeled:s0':
                attrs['selinux'] = entry['label'].encode()+b'\0'
            if 'cap' in entry:
                attrs['capability'] = bytes.fromhex(entry['cap'])
            for name,value in attrs.items():
                src = name+str(idx)
                (work/src).write_bytes(value)
                commands.append(f'ea_set -f {src} {path} security.{name}')
        debug(image,commands,work,True)
        for key,entry in layout.items():
            if 'cap' in entry and key.startswith(part+':'):
                path = key.split(':',1)[1]
                debug(image,[f'ea_get -f check {path} security.capability'],work)
                if (work/'check').read_bytes()!=bytes.fromhex(entry['cap']):
                    raise ValueError('capability '+path)
    subprocess.run(['e2fsck','-fn',image],check=True,capture_output=True)


def assemble(out, packages, components, private, module, audit=False, comparison=None, dev_rs_sha256=None):
    layout = load()
    files, report = plan(layout,packages,components,private,module)
    if dev_rs_sha256 is not None:
        path = 'system/lib64/librender_service.z.so'
        row = report.get(path, {})
        if (not re.fullmatch('[a-f0-9]{64}', dev_rs_sha256)
                or row.get('origin') != 'adaptation' or row.get('status') != 'different'
                or row.get('sha256') != dev_rs_sha256 or files[path].is_symlink()):
            raise ValueError('expected a matching, rebuilt RenderService component')
        report[path] = dict(origin='adaptation', status='development',
                            sha256=dev_rs_sha256, baseline=layout['system:/'+path]['sha256'])
    if comparison is not None:
        for path,row in report.items():
            if row['status'] not in ('missing','different') or row['origin'] not in ('package','adaptation'):
                continue
            key = 'system:/'+path if path.startswith('system/') else 'vendor:'+path[6:]
            ref = comparison/path
            result, sha = compare_file(layout[key],ref)
            if result=='exact':
                files[path] = ref
                report[path] = dict(origin='reference_only',status=result,sha256=sha,rejected=row)
    stats = Counter((row['origin'],row['status']) for row in report.values())
    print(sorted(stats.items()),flush=True)
    (out/'provenance.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    mismatches = [k for k,v in report.items() if v['status'] in ('missing','different')]
    if mismatches:
        raise ValueError(f'{len(mismatches)} unresolved inputs: {mismatches[:6]}')
    if audit:
        return
    entries = {}
    for key,item in layout.items():
        name = file_path(key)
        if not name.startswith(('/system/','/vendor/')) and key!='system:/system':
            continue
        if name==ICU:
            continue
        entry = item.copy()
        if 'sha256' in entry:
            entry['sha256'] = report[name[1:]]['sha256']
        entries[name.rstrip('/')] = entry
    for part in SPECS:
        image = out/(part+'.img')
        format_image(part,image,layout,files)
        print(part,verify(image,part,entries,module),flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ['out','packages','components','private','module']:
        parser.add_argument(key,type=Path)
    parser.add_argument('--audit',action='store_true')
    opts=parser.parse_args()
    opts.out.mkdir(parents=True,exist_ok=False)
    assemble(**vars(opts))
