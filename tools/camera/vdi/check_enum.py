"""Fail the enumeration-only build if a worker or capture dependency survives."""
from pathlib import Path
import re
import subprocess
import sys

LIBS = {'libmetadata.z.so', 'libc++.so', 'libutils.z.so', 'libc.so'}
MARKER = 'pantherCameraEnumerationOnly'


def verify(symbols, dynamic):
    if set(re.findall(r'\(NEEDED\).*?\[([^]]+)\]', dynamic)) != LIBS:
        raise ValueError('unexpected enumeration VDI dependencies')
    exported = set()
    for row in symbols.splitlines():
        fields = row.split()
        if len(fields) < 8 or not fields[0].endswith(':'):
            continue
        name = fields[7].split('@')[0]
        if fields[6] == 'UND':
            if name in {'getpeername', 'getsockopt', 'send', 'sendmsg', 'recv', 'recvmsg', 'shutdown',
                        'socket', 'socketpair', 'connect', 'poll', 'ioctl', 'mmap', 'open', 'openat',
                        'dlopen', 'pthread_create'}:
                raise ValueError(f'unexpected enumeration import {name}')
        elif fields[3:6] == ['OBJECT', 'GLOBAL', 'DEFAULT']:
            exported.add(name)
    if not {MARKER, 'hdfVdiDesc'}.issubset(exported):
        raise ValueError('missing enumeration-only or HDF marker')


def verify_stubs(disassembly):
    # SDK 23 AArch64 -O2. Fail closed if a toolchain change alters these
    # three methods. In particular, a successful OpenCamera is never valid.
    for method, values in [('OpenCamera', {'#-4', '#-0x4'}),
                           ('SetFlashlight', {'#-4', '#-0x4'}),
                           ('CloseAllCameras', {'wzr', '#0', '#0x0'})]:
        bodies = re.findall(r'^[0-9a-f]+ <.*::Host::' + method + r'\(.*>:\n((?:[^\n]+\n)+)',
                            disassembly + '\n', re.MULTILINE)
        if len(bodies) != 1:
            raise ValueError(f'missing or duplicate stub {method}')
        ops = [row.split()[1:] for row in bodies[0].splitlines()]
        if not any(ops == [['mov', 'w0,', value], ['ret']] for value in values):
            raise ValueError(f'unexpected enumeration stub {method}')


if __name__ == '__main__':
    tool, binary = sys.argv[1:]
    verify(*(subprocess.check_output([tool, '--wide', flag, binary], text=True)
             for flag in ('--dyn-syms', '--dynamic')))
    dump = Path(tool).with_name('llvm-objdump')
    verify_stubs(subprocess.check_output([dump, '-Cd', '--no-show-raw-insn', binary], text=True))
    print('VDI_ENUM_ONLY_OK ' + Path(binary).name)
