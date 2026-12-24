"""Check one native capture and exactly three ArkWeb runs in one DevProbe process."""
import argparse
from pathlib import Path
import re


def check(native, web):
    for pattern in (
        r'EGL OpenHarmony 1\.5 .*', r'GL Mali-G710 OpenGL ES 3\.[0-9] .*',
        r'GLES verified 32 x 256 x 256 RGBA8', r'gles-rc=0',
        r'Vulkan Mali-G710 1\.[0-9]+', r'Vulkan compute verified 8 x 1080 x 2400 RGBA8',
        r'vk-rc=0', r'RGB565 verified 4 x 64 x 64', r'RGB10_A2 verified 4 x 64 x 64',
        r'RGBA16F verified 4 x 64 x 64',
    ):
        if sum(bool(re.fullmatch(pattern, line)) for line in native.splitlines()) != 1:
            raise ValueError(f'missing or duplicate native result {pattern}')
    records = []
    for line in web.splitlines():
        if 'DevProbeGL ' not in line:
            continue
        match = re.fullmatch(
            r'\d+-\d+ ([\d:.]+)\s+(\d+)\s+\d+ I \S+/DevProbe: DevProbeGL '
            r'(webgl2?) PASS 8x64x64 Mali-G710', line)
        if not match:
            raise ValueError('unexpected WebGL result')
        records.append(match.groups())
    if ([api for _, _, api in records] != ['webgl', 'webgl2'] * 3 or
            len({pid for _, pid, _ in records}) != 1 or
            len({stamp for stamp, _, _ in records}) != 6):
        raise ValueError('expected three distinct WebGL 1/2 pairs in one process')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('native', type=Path)
    parser.add_argument('web', type=Path)
    args = parser.parse_args()
    check(args.native.read_text(), args.web.read_text())
    print('Native GLES, Vulkan compute and three ArkWeb WebGL 1/2 pairs verified')
