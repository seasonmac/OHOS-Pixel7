"""Score signed DevProbe ALS estimates against the two black controls."""
from pathlib import Path
from statistics import median
import re
import sys

from tools.power.check_feedback import require
from tools.power.strips import measure


def score(text):
    kind, raw = measure(text)
    require(kind == 'bias', 'wrong experiment')
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    predictions = {}
    corrected = [[] for _ in raw]
    biases = [[] for _ in raw]
    for line in text.splitlines():
        if 'DevProbe: opt ' not in line or line.split()[2] != pid:
            continue
        row = line.split('DevProbe: opt ')[1].split()
        if row[0] == 'bias':
            _, stamp, estimate, result = row
            require(stamp not in predictions, 'duplicate prediction')
            predictions[stamp] = float(estimate), float(result)
        elif row[0] == 'light':
            _, index, ms, stamp, lux = row
            require(stamp in predictions, 'missing prediction')
            estimate, result = predictions.pop(stamp)
            require(0 <= estimate <= 96 and abs(float(lux)-estimate-result) < 0.00002,
                    'incorrect subtraction')
            biases[int(index)].append(estimate)
            if int(ms) >= 1200:
                corrected[int(index)].append(result)
    require(not predictions and all(len(set(group)) == 1 for group in biases),
            'unmatched or changing prediction')
    require([biases[i][0] for i in (0,1,18,19)] == [0,89.5,89.5,0], 'wrong controls')
    reference = (raw[0]+raw[19])/2
    require(abs(raw[0]-raw[19]) < 1, 'unstable dark reference')
    # Exclude all four controls and give each of the 16 novel patterns equal weight.
    estimates = list(map(median, corrected))[2:18]
    before = [abs(x-reference) for x in raw[2:18]]
    after = [abs(x-reference) for x in estimates]
    return dict(reference=round(reference,3), raw_mae=round(sum(before)/16,3),
                corrected_mae=round(sum(after)/16,3), worst=round(max(after),3),
                negative=sum(x < 0 for x in estimates),
                improved=sum(y < x for x,y in zip(before,after)),
                residuals=[round(x-reference,3) for x in estimates])


if __name__ == '__main__':
    for name in sys.argv[1:]:
        print(name, score(Path(name).read_text()))
