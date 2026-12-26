"""Offline P10 region and FTH ABI extraction. No input stream or device access."""
from hashlib import sha256
from pathlib import Path
import json
import struct
import sys
from ..static_config import static_config
from ..storage_stage import GOODIX, verify


MODULE_SHA = '89aade10b1993a93eab3c38f41a3e2fade5b3b314ae5a75d2594acf0e22fdb06'


def immediate(data, offset, register):
    # ARM64 MOVZ Wd, #imm16 (no shift). Inputs are pinned before decoding.
    word, = struct.unpack_from('<I', data, offset)
    if word & 0xffe0001f != 0x52800000 | register:
        raise ValueError('unexpected MOVZ')
    return (word >> 5) & 0xffff


def extract(root, module):
    if sha256(module).hexdigest() != MODULE_SHA:
        raise ValueError('unexpected target FTH module')
    files = verify(root)
    hal, utils = files['private/libgf_hal.so'], files['private/fp_utils.so']
    service = files['private/'+GOODIX]
    x, y, radius = static_config(hal, 7)
    props = files['private/build.prop'].splitlines()
    if any(line.startswith((b'persist.vendor.udfps.fth.', b'persist.vendor.udfps.fps_touch_handler'))
           for line in props):
        raise ValueError('review overridden FTH defaults')
    # HAL getConfig() passes the rectangle [x-r,y-r,x+r,y+r] to Configure.
    # fp_utils multiplies each coordinate by its touch resolution scale.
    enabled = immediate(hal, 0x74c04, 1)
    service_enabled = immediate(service, 0xb6d8, 1)
    down_up = immediate(service, 0x11d9c, 1)
    if service_enabled != enabled or down_up != 1:
        raise ValueError('unexpected touch event defaults')
    scale = immediate(utils, 0x2f5f0, 1)
    version_query = immediate(utils, 0x2fb70, 1)
    status_query = immediate(utils, 0x300cc, 1)
    set6 = immediate(utils, 0x2f89c, 20)
    set7 = immediate(utils, 0x2f86c, 20)
    # .rodata and .text of the exact CP2A module. fth_ioctl dispatches
    # command 101..117 via relative offsets based at 0xea8.
    def target(cmd):
        if not 101 <= cmd <= 117:
            raise ValueError('out-of-table command')
        return 0xea8 + struct.unpack_from('<i', module, 0x820 + 4 * (cmd - 101))[0]
    if (target(status_query), immediate(module, 0x1b40 + 0x1154, 2)) != (0x10d0, 1):
        raise ValueError('unexpected FTH status layout')
    version = immediate(module, 0x1b40 + target(version_query) + 4, 9)
    if (enabled, scale, version, target(set6), target(set7)) != (1, 1, 7, 0x1500, 0x1274):
        raise ValueError('factory and target FTH ABI mismatch')
    return dict(display_selector=7, center_x=x, center_y=y, radius=radius,
                handler_default=bool(enabled), down_up_default=bool(down_up),
                scale_default=scale, version_query=version_query, version=version,
                status_query=status_query, configure_command=set7, module_sha256=MODULE_SHA,
                region=[v * scale for v in (x-radius, y-radius, x+radius, y+radius)],
                release_region=[v * scale for v in (x-2*radius, y-2*radius, x+2*radius, y+2*radius)])


if __name__ == '__main__':
    root, module, header = map(Path, sys.argv[1:])
    values = extract(root, module.read_bytes())
    with header.open('x') as output:
        for key in ('display_selector', 'center_x', 'center_y', 'radius', 'scale_default', 'version_query', 'version',
                    'status_query', 'configure_command'):
            print('#define FTH_'+key.upper(), values[key], file=output)
    print(json.dumps(values, indent=2))
