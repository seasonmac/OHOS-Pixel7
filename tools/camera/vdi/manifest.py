"""Generate a static diagnostic profile from a complete CP2A run."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ability.extract import extract
from hwl import check


def generate(log):
    check(log, config=True, lwis=True, binder=True, mali=True, janeiro=True, gxp=True, cl=True,
          metadata=True, session=True, mapper=True, configure=True, frame=True)
    lines = iter(extract(log).splitlines())
    rows = []
    for line in lines:
        index, facing, angle, left, top, width, height, count = map(int, line.split())
        outputs = [next(lines) for _ in range(count)]
        if '35 640 480' not in outputs:
            raise ValueError('validated stream missing from sensor characteristics')
        rows.append(f'    {{"{index}", {facing}, {angle}, {{{left}, {top}, {left+width}, {top+height}}}}},')
    if len(rows) != 2:
        raise ValueError('incomplete dual-camera report')
    return ('constexpr Record records[] = {\n' + '\n'.join(rows) + '\n};')


if __name__ == '__main__':
    print(generate(Path(sys.argv[1]).read_text()))
