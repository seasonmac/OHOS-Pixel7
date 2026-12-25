"""Validate factory creation only. No camera API or stream claims."""
import re
import sys
from pathlib import Path


def check(log, config=False, lwis=False, binder=False, mali=False, janeiro=False, gxp=False, cl=False):
    lines = log.splitlines()
    if len(lines) < 10 or not re.fullmatch('[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', lines[0]):
        raise ValueError('missing boot ID')
    if not all(re.fullmatch('[1-9][0-9]*', pid) for pid in lines[1:3]):
        raise ValueError('missing service PIDs')
    isolated = "private" if binder else "absent"
    required = [
        f'hwl isolated uid=65534 binder={isolated} configs={int(config)}',
        'hwl create begin',
        'hwl property ro.board.platform=gs201',
        'hwl property ro.boot.hw.soc.rev=2',
        'hwl create returned nonnull=1',
        'hwl exit=0',
        'RESTORED',
    ]
    if mali:
        required.insert(0, 'hwl mali private=1 node=10:105 access=rw')
    if binder:
        required.insert(0, 'hwl binderfs private=1 protocol=8 manager=absent')
    if lwis:
        required.insert(0, 'hwl lwis idle=24 bound=24')
        required.insert(-1, 'hwl lwis idle=24 bound=0')
    if janeiro:
        required.insert(0, 'hwl Janeiro bound')
        required[-1:] = ['hwl firmware path restored', 'REBOOT_REQUIRED']
        if not any(re.fullmatch(r'hwl edgetpu class=janeiro private=1 dev=[1-9][0-9]*:[0-9]+', x)
                   for x in lines):
            raise ValueError('missing Janeiro node')
    if gxp:
        if not janeiro or not any(re.fullmatch(r'hwl gxp class=gxp private=1 dev=[1-9][0-9]*:[0-9]+', x)
                                  for x in lines):
            raise ValueError('missing GXP node')
        required.insert(1, 'hwl GXP bound')
        if 'hwl path open errno=0 /dev/gxp' not in lines:
            raise ValueError('GXP device not opened')
    if cl:
        if not mali or 'hwl property persist.vendor.camera.segmenter.enable_dsp=false' not in lines:
            raise ValueError('missing segmenter configuration')
        if not any('Rectiface creates CL segmenter.' in x for x in lines):
            raise ValueError('OpenCL selection not observed')
    if lines[-1:] != required[-1:] or any(line.startswith(('hwl abort', 'libc: Fatal')) for line in lines):
        raise ValueError('factory process failed or device state changed')
    start = 3
    for item in required:
        start = lines.index(item, start) + 1
    if mali:
        block = lines[lines.index("hwl create returned nonnull=1")+1:lines.index("hwl exit=0")]
        details = [line for line in block if line.startswith("hwl id")]
        if not details or not re.fullmatch(r"hwl ids rc=0 count=[1-9][0-9]?", details[0]):
            raise ValueError("missing ID result")
        count = int(details[0].split("=")[-1])
        values = set()
        if len(details) != count + 1 or count > 32:
            raise ValueError("invalid camera count")
        for index, row in enumerate(details[1:]):
            item = re.fullmatch(f"hwl id index={index} value=([0-9]+)", row)
            if not item or int(item[1]) >= 2**32 or int(item[1]) in values:
                raise ValueError("invalid camera ID")
            values.add(int(item[1]))
        if gxp and values != {0, 1}:
            raise ValueError('unexpected panther camera IDs')
    if sum(line.startswith('hwl create returned') for line in lines) != 1:
        raise ValueError('unexpected creation count')


if __name__ == '__main__':
    mode = sys.argv[2] if len(sys.argv) > 2 else ''
    check(Path(sys.argv[1]).read_text(), bool(mode), mode in ('--lwis', '--binderfs', '--mali', '--janeiro'),
          mode in ('--binderfs', '--mali', '--janeiro'), mode in ('--mali', '--janeiro'), mode == '--janeiro',
          '--gxp' in sys.argv[3:], '--cl' in sys.argv[3:])
