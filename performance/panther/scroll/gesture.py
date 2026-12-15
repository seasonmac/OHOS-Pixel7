"""Emit a one-gesture device script for a verified test session. No HDC actions."""
import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent


def generate(rs, render, comp, host, worker, split=False, back=False):
    ids = dict(RSID=rs, THREAD=render, COMPID=comp, HOSTID=host, WORKID=worker)
    if min(ids.values()) <= 1 or len(set(ids.values())) != len(ids):
        raise ValueError('Expected five distinct process or thread IDs above 1')
    stream = (HERE / 'stream253.sh').read_text().replace('1 24', '1 15').replace('sleep .32', 'sleep .29')
    script = (HERE / 'io280.sh').read_text()
    move = '540 620 540 1890' if back else '540 1890 540 620'
    for key, value in ids.items():
        script = script.replace(key, str(value))
    script = script.replace('STREAM280', stream).replace('ARM280', str(int(split)))
    return script.replace('COMMAND', 'uinput -T -m ' + move + ' 1800')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ['rs', 'render', 'comp', 'host', 'worker']:
        parser.add_argument(field, type=int)
    parser.add_argument('--split', action='store_true')
    parser.add_argument('--back', action='store_true')
    print(generate(**vars(parser.parse_args())))
