"""Fail closed on any change among existing types in decompiled policy."""
from collections import Counter
from pathlib import Path
import re
import sys

work = Path(sys.argv[1])
types = ['sa30d', 'sa30d_exec', 'sa_sa30', 'sa30_secret']
new_type = re.compile(r'\b(?:' + '|'.join(types) + r')\b')
base = (work / 'base.cil').read_text().splitlines()
result = (work / 'policy.cil').read_text().splitlines()
unchanged = []
increment = []
for line in result:
    if not new_type.search(line):
        unchanged.append(line)
    else:
        increment.append(line)
        if line.startswith('(typeattributeset '):
            unchanged.append(re.sub(r' +' + new_type.pattern, '', line))
if Counter(base) != Counter(unchanged):
    raise SystemExit('non-SA30 policy changed')
if any(f'(type {t})' not in increment for t in types):
    raise SystemExit('missing SA30 types')
allow = {line for line in increment if line.startswith('(allow ') and ' sa_sa30 ' in line}
if allow != {'(allow sa30d sa_sa30 (samgr_class (add get)))',
             '(allow audio_server sa_sa30 (samgr_class (get)))',
             '(allow av_codec_service sa_sa30 (samgr_class (get)))'}:
    raise SystemExit('unexpected Samgr access')
(work / 'increment.cil.txt').write_text('\n'.join(increment) + '\n')
print('preserved baseline declarations and rules:', len(base))
