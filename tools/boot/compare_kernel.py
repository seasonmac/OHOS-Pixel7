"""Compare panther's running kernel notes with the kernel in a verified boot_a."""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import uuid


def build_id(notes):
    """Extract the unique GNU build ID from a complete little-endian ELF note area."""
    ids = []
    offset = 0
    while offset < len(notes):
        if len(notes) - offset < 12:
            raise ValueError('truncated note header')
        namesz, size, kind = struct.unpack_from('<III', notes, offset)
        start = offset + 12
        desc = start + ((namesz + 3) & ~3)
        offset = desc + ((size + 3) & ~3)
        if offset > len(notes):
            raise ValueError('truncated note body')
        if kind == 3 and notes[start:start+namesz] == b'GNU\0':
            if size != 20:
                raise ValueError('unexpected panther build ID size')
            ids.append(notes[desc:desc+size].hex())
    if len(ids) != 1:
        raise ValueError('missing or ambiguous build ID')
    return ids[0]


def kernel_id(image):
    # The embedded vDSOs also have GNU notes. The main 6.1 kernel has both
    # LINUX_ELFNOTE_BUILD_SALT and LINUX_ELFNOTE_LTO_INFO, in that order.
    prefix = (struct.pack('<III8s4x', 6, 1, 0x100, b'Linux') +
              struct.pack('<III8s4x', 6, 4, 0x101, b'Linux'))
    if image.count(prefix) != 1:
        raise ValueError('unknown panther kernel note layout')
    pos = image.index(prefix)
    return build_id(image[pos:pos+len(prefix)+36])


def unpack(boot):
    if len(boot) < 4096 or boot[:8] != b'ANDROID!' or struct.unpack_from('<I', boot, 40)[0] not in (3, 4):
        raise ValueError('expected boot v3/v4')
    size, = struct.unpack_from('<I', boot, 8)
    if not size or size > len(boot) - 4096:
        raise ValueError('invalid kernel size')
    kernel = boot[4096:4096+size]
    if kernel[:4] != bytes.fromhex('02214c18'):
        raise ValueError('expected legacy LZ4 kernel')
    return subprocess.check_output(['lz4', '-dc'], input=kernel, timeout=30)


def check(serial, path):
    def shell(cmd):
        return subprocess.check_output(['hdc', '-t', serial, 'shell', cmd], text=True, timeout=45).strip()

    targets = subprocess.check_output(['hdc', 'list', 'targets', '-v'], text=True, timeout=10)
    if not any(row.split()[:3] == [serial, 'USB', 'Connected'] for row in targets.splitlines()):
        raise ValueError('USB target missing')
    boot_id = str(uuid.UUID(shell('cat /proc/sys/kernel/random/boot_id')))
    if (shell('param get ohos.boot.hardware') != 'panther' or
            shell("grep '^androidboot.slot_suffix ' /proc/bootconfig") != 'androidboot.slot_suffix = "_a"'):
        raise ValueError('expected panther booted on A')
    boot = path.read_bytes()
    digest = hashlib.sha256(boot).hexdigest()
    if shell('sha256sum /dev/block/by-name/boot_a').split() != [digest, '/dev/block/by-name/boot_a']:
        raise ValueError('local image differs from boot_a')
    stored = kernel_id(unpack(boot))
    notes = shell('od -An -v -tx1 /sys/kernel/notes')
    if not re.fullmatch(r'[0-9a-fA-F\s]{1,4096}', notes):
        raise ValueError('invalid kernel notes')
    live = build_id(bytes.fromhex(notes))
    if shell('cat /proc/sys/kernel/random/boot_id') != boot_id:
        raise ValueError('device restarted during comparison')
    print(f'boot_id={boot_id} boot_a_sha256={digest}')
    print(f'stored={stored} running={live} matched={int(stored == live)}')
    return stored == live


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial')
    parser.add_argument('boot', type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if check(args.serial, args.boot) else 1)
