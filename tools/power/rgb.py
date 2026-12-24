"""Calibrate from single-channel ramps, keeping mixed colors out of the fit."""
from pathlib import Path
import re
import sys

from tools.power.check_feedback import require
from tools.power.strips import measure

PALETTE = ('000000 FFFFFF 400000 800000 C00000 FF0000 004000 008000 00C000 00FF00 '
           '000040 000080 0000C0 0000FF 808080 F38930 26BFDB CA52D6 FFFFFF 000000').split()


def read(text):
    mode, values = measure(text)
    require(mode == 'rgb', 'expected rgb')
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    colors, = [s.split('opt colors ')[1] for s in text.splitlines()
               if 'DevProbe: opt colors ' in s and s.split()[2] == pid]
    require(colors.split(',') == ['#'+c for c in PALETTE], 'wrong color order')
    require(abs(values[0]-values[19]) < 0.6, 'ambient drift')
    dark = (values[0]+values[-1])/2
    ramps = [[0.] + [v-dark for v in values[i:i+4]] for i in (2,6,10)]
    panel = int(re.search(r'^panel=(\d+)$', text, re.M)[1])
    white = (values[1]+values[18])/2-dark
    # Dark swatches near the noise floor must not create negative light.
    for ramp in ramps:
        for i in range(1,5):
            ramp[i] = max(ramp[i], ramp[i-1])
    require(sum(r[-1] for r in ramps) > 0, 'empty ramps')
    return panel, ramps, white, [(c,v-dark) for c,v in zip(PALETTE[14:18], values[14:18])]


def predict(ramps, color):
    total = 0
    for ramp, start in zip(ramps, (0,2,4)):
        x = int(color[start:start+2],16)
        i = x//64
        total += ramp[i]+(ramp[i+1]-ramp[i])*(x-i*64)/(63 if i == 3 else 64)
    return total


def table(logs):
    rows = []
    for path in logs:
        panel, ramps, white, _ = read(Path(path).read_text())
        rows.append((panel,[round(white,4)]+[round(v,4) for ramp in ramps for v in ramp]))
    require(sorted(p for p,_ in rows) == [96,418,2521], 'need all three fixed levels')
    return '\n'.join(f"const LEVEL_{panel}: number[] = {row}" for panel,row in sorted(rows))


def compare(calibration, validation):
    from tools.power.light_bias import MIX, score
    panel, ramps, white, _ = read(calibration)
    mode, values = measure(validation)
    require(mode == 'mix' and f'panel={panel}' in validation.splitlines(), 'panel mismatch')
    result = score(validation)
    reference = (values[0]+values[19])/2
    scale = white / predict(ramps, 'FFFFFF')
    errors = []
    for color, value, residual in zip(MIX[2:18], values[2:18], result['residuals']):
        bias = predict(ramps, color)
        errors.append(abs(value-reference-bias))
        require(abs(value-reference-bias*scale-residual) < .003, 'prediction mismatch')
    result['unscaled_mae'] = round(sum(errors)/16,3)
    result['worst_color'] = MIX[2:18][max(range(16),key=lambda i: abs(result['residuals'][i]))]
    return result


if __name__ == '__main__':
    if sys.argv[1] == '--compare':
        print(compare(Path(sys.argv[2]).read_text(), Path(sys.argv[3]).read_text()))
        sys.exit()
    if sys.argv[1] == '--table':
        print(table(sys.argv[2:]))
        sys.exit()
    for path in sys.argv[1:]:
        panel, ramps, white, cases = read(Path(path).read_text())
        scale = white/predict(ramps,'FFFFFF')
        print(panel, round(white,3), round(scale,4), [[round(v,3) for v in r] for r in ramps])
        for color, observed in cases:
            est = predict(ramps, color)
            print(color, round(observed,3), round(est,3), round(observed-est,3),
                  round(observed-est*scale,3))
