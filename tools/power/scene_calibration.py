"""Export measured DevProbe constants for the native foreground reader."""
from pathlib import Path
import re
import sys
src = Path('tools/devprobe/app/entry/src/main/ets/pages')
with open(sys.argv[1], 'w') as out:
    for file,names,size in [('LightBias', ['X','Y','X_LUX','Y_LUX'],10),
                            ('ColorBias',['LEVEL_2521','LEVEL_418','LEVEL_96'],16)]:
        text = (src/(file+'.ets')).read_text()
        for name in names:
            values, = re.findall(r'^const '+name+r': number\[\] = \[([0-9., ]+)\]$', text, re.M)
            if len(values.split(',')) != size:
                raise ValueError(name)
            print('static const double '+name+'[] = {' + values + '};',file=out)
