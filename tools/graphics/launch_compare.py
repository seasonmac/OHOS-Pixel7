"""Compare DevProbe main-page launches from one boot, with matched panel settings."""
from pathlib import Path
import re
import statistics
import sys

from tools.graphics.launch import analyze


def compare(*runs):
    if not runs or len(runs) % 2:
        raise ValueError('pass paired runs in baseline, candidate order')
    panel = set()
    boots = set()
    seen = set()
    groups = ([], [])
    for i, raw in enumerate(runs):
        rows = analyze(raw, main=True)
        panel.update(re.findall(r'^PANEL (.*)$', raw, re.M))
        boots.update(re.findall(r'^[0-9a-f-]{36}$', raw, re.M))
        ids = set(re.findall(r'^FOCUS (\d+) ', raw, re.M))
        if seen & ids:
            raise ValueError('duplicated process across runs')
        seen.update(ids)
        groups[i % 2].extend(rows)
    if len(boots) != 1 or len(panel) != 1:
        raise ValueError('boot or panel mismatch')
    result = {}
    for key in groups[0][0]:
        a, b = (statistics.median(row[key] for row in rows) for rows in groups)
        result[key] = (a, b, b - a)
    return result


if __name__ == '__main__':
    print("metric baseline_median candidate_median delta (ms or KiB)")
    for name, values in compare(*(Path(p).read_text() for p in sys.argv[1:])).items():
        print(name, *values)
