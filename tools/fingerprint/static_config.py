"""Resolve the observed CP3A display selector against the stock Panther configuration."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import struct

LIB_SHA256 = '1599b83c73859616b40fed2b4288be1259968b362b1ab06577d74358b6dcebc8'


def observed_type(log):
    values = re.findall(r'^hal_display_type=(.*)$', log, re.M)
    if len(values) != 1 or not re.fullmatch(r'[0-9]+', values[0]):
        raise ValueError('expected one HAL display selector')
    return int(values[0])


def static_config(data, display_type):
    if sha256(data).hexdigest() != LIB_SHA256:
        raise ValueError('wrong CP3A HAL')
    # CP3A file offsets equal virtual addresses for .text and .rodata.
    # getDisplayType's platform 3/product 4 branch returns MOVZ W8, #type.
    def word(offset):
        return struct.unpack_from('<I', data, offset)[0]

    def address(pc, page=False):
        insn = word(pc)
        imm = ((insn >> 5 & 0x7ffff) << 2) | (insn >> 29 & 3)
        if imm & (1 << 20):
            imm -= 1 << 21
        return (pc & ~4095) + imm * 4096 if page else pc + imm

    if display_type != (word(0x69f50) >> 5 & 0xffff):
        raise ValueError('HAL did not select the Panther display')
    # CustomizedSensorConfigProvider::getConfig uses a byte jump table.
    # In the Panther arm, ADRP/LDR D2 load the coordinate pair, while
    # MOVZ X8 supplies the radius. No code from the ELF is executed here.
    index = display_type - 2
    case = address(0x7496c) + 4 * data[address(0x74968) + index]
    if case != 0x74a28:
        raise ValueError('unexpected CP3A geometry branch')
    pair = address(case, page=True) + (word(case + 4) >> 10 & 0xfff) * 8
    x, y = struct.unpack_from('<II', data, pair)
    radius = word(case + 8) >> 5 & 0xffff
    return x, y, radius


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hal', type=Path)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    selector = observed_type(args.log.read_text())
    x, y, radius = static_config(args.hal.read_bytes(), selector)
    print(f'static_config display_type={selector} x={x} y={y} radius_px={radius}')
