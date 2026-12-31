"""Check paired allocator trials in execution order, including negative controls."""
from pathlib import Path
import re
import sys


def check(text):
    lines = text.splitlines()
    if not lines or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', lines[0]):
        raise ValueError('missing boot ID')
    it = iter(lines)
    boot = next(it)

    def expect(want):
        got = next(it, None)
        if got != want:
            raise ValueError(f'expected {want!r}, got {got!r}')

    colors = {37: ('ff0000ff', 'ff00ff00', 'ffff0000'),
              4: ('0000f800', '000007e0', '0000001f'),
              64: ('c00003ff', 'c00ffc00', 'fff00000', 'bfe80401')}
    pixels = 0
    for _ in range(3):
        for variant in ('control', 'candidate'):
            expect('gpu=Mali-G710')
            expect(f'allocator={variant}')
            for width in (1080, 1087, 1088, 1089, 1080):
                for fmt, native, bpp in [(37, 12, 4), (4, 3, 2), (64, 34, 4)]:
                    pitch = ((width*bpp+63)//64)*64
                    expect(f'format={fmt} native={native} pitch={pitch}')
                    if variant == 'control' and fmt != 37:
                        expect(f'gbm format={fmt} result=-2 handle=0')
                        continue
                    expect(f'gbm format={fmt} result=0 handle=1')
                    expect(f'gbm width={width} height=2292 stride={pitch} size={((pitch*2292+4095)//4096)*4096}')
                    expect(f'gbm native={native} usage=308 reserved=0/0 fd_valid=1')
                    for i, color in enumerate(colors[fmt]):
                        expect(f'channel={i} expected={color} mismatch=0')
                    expect(f'gradient format={fmt} pixels={width*2292} mismatch=0')
                    expect(f'gbm released={fmt}')
                    pixels += width*2292
            expect('rc=0')
    expect(boot)
    if next(it, None) is not None:
        raise ValueError('unexpected trailing events')
    return pixels


if __name__ == '__main__':
    print('verified gradient pixels:', check(Path(sys.argv[1]).read_text()))
