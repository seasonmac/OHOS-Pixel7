"""Produce a separate 0077 test patch without changing the shipped patch series."""
from pathlib import Path
import sys


def delayed(patch):
    line = '+                scanTime = 1;'
    if patch.splitlines().count(line) != 1 or 'TryPantherHistoryScan(scanStyle)' not in patch:
        raise ValueError('unexpected history scan patch')
    # On panther the driver can take >1.2 s just to start the first scan.
    # Leave the normal selection failure and STA cancellation paths intact.
    return patch.replace(line, '+                scanTime = 4;')


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[3]/'patches/0077-panther-wifi-history.patch'
    with Path(sys.argv[1]).open('x') as out:
        out.write(delayed(source.read_text()))
