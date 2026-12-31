"""Validate CP2A HWL probe logs through optional bounded frame sequences."""
import re
import sys
from pathlib import Path


def check_metadata(block, ids, session, configure, frame, burst=False, counts=None, kit=False):
    rows = iter(line for line in block if line.startswith((
        'hwl partial_count ', 'hwl configure', 'hwl frame ', 'hwl buffer ', 'hwl request ', 'hwl pool ',
        'hwl id ', 'hwl session ', 'hwl wrapped ', 'hwl device ', 'hwl characteristics ', 'hwl tags ', 'hwl metadata ', 'hwl output ')))

    def expect(pattern):
        row = next(rows, '')
        match = re.fullmatch(pattern, row)
        if not match:
            raise ValueError(f'expected {pattern}, got {row!r}')
        return match

    for index, camera in enumerate(ids):
        expect(f'hwl id index={index} value={camera}')
    expect('hwl wrapped valid=1 moved=1')
    facings = set()
    previous_timestamp = 0
    for camera in ids:
        expect(f'hwl device id={camera} rc=0 valid=1')
        expect(f'hwl characteristics id={camera} rc=0 valid=1')
        if kit or counts is not None:
            expect(f'hwl partial_count id={camera} count=(?:[1-9]|[12][0-9]|3[0-2])')
        expect(f'hwl tags id={camera} rc=0/0/0/0')
        result = expect(f'hwl metadata id={camera} facing=([01]) orientation=(?:0|90|180|270) '
                        'active=[0-9]+,[0-9]+,[1-9][0-9]*,[1-9][0-9]* '
                        'entries=([1-9][0-9]*) streams=([1-9][0-9]*)')
        facings.add(result[1])
        if int(result[2]) < 4 or int(result[3]) > 4096:
            raise ValueError('invalid metadata count')
        outputs = set()
        for _ in range(int(result[3])):
            output = expect(f'hwl output id={camera} format=(-?[0-9]+) size=([1-9][0-9]*)x([1-9][0-9]*)')
            outputs.add(tuple(map(int, output.groups())))
        if len(outputs) != int(result[3]):
            raise ValueError('duplicate output configuration')
        if session:
            expect(f'hwl session begin id={camera}')
            expect(f'hwl session id={camera} rc=0 valid=1')
            if configure:
                if (35, 640, 480) not in outputs:
                    raise ValueError('640x480 YUV not advertised')
                expect(f'hwl configure begin id={camera} stream=0 format=35 size=640x480')
                expect(f'hwl configure id={camera} rc=0 single=1')
                stream = expect(f'hwl configured id={camera} stream=0 format=35 max=([1-9][0-9]*) '
                                'producer=[0-9]+ consumer=[0-9]+')
            if frame:
                if int(result[1]) != 1 - camera:
                    raise ValueError('unexpected panther lens facing')
                managed = None
                for _ in range(counts[camera] if counts else (8 if burst else 1)):
                    allocated = expect(f'hwl buffer id={camera} allocation=0 managed=([01])')
                    if managed is not None and managed != allocated[1]:
                        raise ValueError('buffer management changed within session')
                    managed = allocated[1]
                    expect(f'hwl request id={camera} rc=0 accepted=1')
                    pool = expect(f'hwl pool id={camera} capacity=([1-8]) issued=([1-8]) returned_mask=([0-9]+)')
                    capacity, issued, mask = map(int, pool.groups())
                    expected = int(stream[1]) if allocated[1] == '1' else 1
                    # The probe issues contiguous buffer IDs starting at 1, including prefetch.
                    if capacity != expected or issued > capacity or mask != (1 << issued) - 1:
                        raise ValueError(f'inconsistent buffer pool for camera {camera}')
                    completed = expect(f'hwl frame id={camera} count=1 timestamp_ns=([1-9][0-9]*) '
                                       'ready=1 error=0 flush=0')
                    timestamp = int(completed[1])
                    if not previous_timestamp < timestamp < 2**64:
                        raise ValueError('non-increasing or invalid shutter timestamp')
                    previous_timestamp = timestamp
            expect(f'hwl session released id={camera}')
        expect(f'hwl device released id={camera} result=0')
    if facings != {'0', '1'} or next(rows, None) is not None:
        raise ValueError('expected front and back metadata exactly once')


def check(log, config=False, lwis=False, binder=False, mali=False, janeiro=False, gxp=False, cl=False,
          metadata=False, session=False, mapper=False, configure=False, frame=False, burst=False, stream=False, kit=False):
    if burst and not frame:
        raise ValueError("burst requires frame validation")
    if frame and not configure:
        raise ValueError('frame requires configure')
    if configure and not mapper:
        raise ValueError('configuration requires local mapper')
    if mapper and not session:
        raise ValueError('mapper validation requires session')
    if session and not metadata:
        raise ValueError('session requires metadata')
    if metadata and not mali:
        raise ValueError('metadata requires ID enumeration')
    lines = log.splitlines()
    if not lines or not re.fullmatch('[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', lines[0]):
        raise ValueError('missing boot ID')
    if len(lines) < 3 or not all(re.fullmatch('[1-9][0-9]*', pid) for pid in lines[1:3]):
        raise ValueError('missing service PIDs')
    if len(lines) == 3:
        raise ValueError('device preparation stopped before HWL execution')
    counts = None
    if stream:
        counts = [sum(row.startswith(f'hwl frame id={side} ') for row in lines) for side in (0, 1)]
        if not (burst and metadata and all(24 <= n < 120 for n in counts)):
            raise ValueError('invalid variable preview length')
    if frame:
        for prefix in ('hwl pool ', 'hwl request ', 'hwl buffer ', 'hwl frame '):
            if sum(line.startswith(prefix) for line in lines) != (sum(counts) if counts else (16 if burst else 2)):
                raise ValueError(f'unexpected number of {prefix.strip()} records')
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
        nodes = [line for line in lines if line.startswith('hwl mali sysfs=')]
        node = re.fullmatch(r'hwl mali sysfs=10:([0-9]{1,7})', nodes[0]) if len(nodes) == 1 else None
        if not node or int(node[1]) >= 2**20:
            raise ValueError('invalid Mali sysfs device number')
        required.insert(0, f'hwl mali private=1 node=10:{node[1]} access=rw')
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
    if mali:
        required.insert(0, nodes[0])
    if cl:
        if not mali or 'hwl property persist.vendor.camera.segmenter.enable_dsp=false' not in lines:
            raise ValueError('missing segmenter configuration')
        if not any('Rectiface creates CL segmenter.' in x for x in lines):
            raise ValueError('OpenCL selection not observed')
    if configure:
        required.insert(next(i for i, x in enumerate(required) if x.startswith('hwl isolated')), 'hwl power dispatch remote=1 ok=1 supported=0 death=0')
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
        values = []
        if len(details) != count + 1 or count > 32:
            raise ValueError("invalid camera count")
        for index, row in enumerate(details[1:]):
            item = re.fullmatch(f"hwl id index={index} value=([0-9]+)", row)
            if not item or int(item[1]) >= 2**32 or int(item[1]) in values:
                raise ValueError("invalid camera ID")
            values.append(int(item[1]))
        if (gxp or metadata) and set(values) != {0, 1}:
            raise ValueError('unexpected panther camera IDs')
        if metadata:
            check_metadata(block, values, session, configure, frame, burst, counts, kit)
        if mapper:
            first = block.index(f'hwl session begin id={values[0]}')
            end = block.index(f'hwl session id={values[0]} rc=0 valid=1')
            markers = [line for line in block[first:end] if line.startswith(('hwl allocator ', 'hwl mapper '))]
            if markers != ['hwl allocator pixel local=1', 'hwl mapper pixel loaded']:
                raise ValueError('missing local Pixel allocator or mapper')
    if sum(line.startswith('hwl create returned') for line in lines) != 1:
        raise ValueError('unexpected creation count')


if __name__ == '__main__':
    mode = sys.argv[2] if len(sys.argv) > 2 else ''
    check(Path(sys.argv[1]).read_text(), bool(mode), mode in ('--lwis', '--binderfs', '--mali', '--janeiro'),
          mode in ('--binderfs', '--mali', '--janeiro'), mode in ('--mali', '--janeiro'), mode == '--janeiro',
          '--gxp' in sys.argv[3:], '--cl' in sys.argv[3:], '--metadata' in sys.argv[3:], '--session' in sys.argv[3:],
          '--mapper' in sys.argv[3:], '--configure' in sys.argv[3:], '--frame' in sys.argv[3:],
          '--burst' in sys.argv[3:], '--stream' in sys.argv[3:], '--kit' in sys.argv[3:])
