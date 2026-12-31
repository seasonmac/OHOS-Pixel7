"""Compare MFC presentation-order samples against software decode of the source MP4."""
from pathlib import Path
import re
import subprocess
import sys

SIZE = 1920 * 1080


def evidence(log, count, codec="hevc"):
    lines = log.splitlines()
    irq = [sum(map(int, line.split()[1:9])) for line in lines if line.endswith('MFC-0')]
    if (len(irq) != 2 or irq[1] - irq[0] < count or f'DEC Normal, {codec.upper()} Encoded Stream' not in log
            or 'rc=0' not in lines or 'num_inst: 0,' not in lines[-1]):
        raise ValueError('missing MFC evidence or incomplete release')
    return irq[1] - irq[0]


def verify(log, reference):
    irqs = evidence(log, 720)
    lines = log.splitlines()
    if 'decoded 720' not in lines:
        raise ValueError('missing EOS')
    frames = [line for line in lines if line.startswith('frame ')]
    if len(frames) != 720 or len(reference) != 720:
        raise ValueError('frame count')
    for idx, (frame, expected) in enumerate(zip(frames, reference)):
        if len(expected) != 72 or frame != f'frame {idx} {expected.hex()}':
            raise ValueError(f'mismatch at frame {idx}')
    return irqs


def verify_resume(log, reference, native=False, codec="hevc"):
    irqs = evidence(log, 737, codec)
    parts = re.split(r'^interrupt sent=(\d+) received=377\nreopen 360$', log, flags=re.M)
    if (len(parts) != 3 or not 377 < int(parts[1]) < 720 or
            'decoded 360' not in parts[2].splitlines() or len(reference) != 720):
        raise ValueError('missing active interruption, seek or EOS')
    missing = []
    for segment, start, stop in [(parts[0], 0, 377), (parts[2], 360, 720)]:
        if native:
            markers = [line for line in segment.splitlines() if line.startswith('native ')]
            expected = [rf'native start={start} config=[1-9]\d* prefix=00000001',
                        rf'native sample=[1-9]\d* pts={start * 1000000 // 30} flags=10 prefix=00000001']
            if start:
                expected.append('native eos')
            if len(markers) != len(expected) or any(not re.fullmatch(p, m) for p, m in zip(expected, markers)):
                raise ValueError('missing native codec config, sync sample or single EOS')
        rows = [line for line in segment.splitlines() if line.startswith(('stamp ', 'frame '))]
        if len(rows) != 2 * (stop - start):
            raise ValueError('missing timestamps or samples')
        for idx in range(start, stop):
            pos = 2 * (idx - start)
            stamp = rows[pos].split()
            pts = idx * 1000000 // 30 if native else round(idx * 1000000 / 30)
            if len(stamp) != 4 or stamp[:3] != ['stamp', str(idx), str(pts)] or int(stamp[3]) < 0:
                raise ValueError(f'incorrect timestamp at frame {idx}')
            if int(stamp[3]) == 0:
                missing.append(idx)
            if len(reference[idx]) != 72 or rows[pos + 1] != f'frame {idx} {reference[idx].hex()}':
                raise ValueError(f'wrong picture at frame {idx}')
    return irqs, missing


def decode(path, codec="hevc"):
    samples = []
    with subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-c:v', codec,
                           '-i', path, '-map', '0:v:0', '-pix_fmt', 'nv12', '-f', 'rawvideo', '-'],
                          stdout=subprocess.PIPE) as proc:
        while data := proc.stdout.read(SIZE * 3 // 2):
            if len(data) != SIZE * 3 // 2:
                raise ValueError('truncated software output')
            sample = bytearray()
            for row in (120, 420, 540, 660):
                for col in (128, 688, 820, 960, 1100, 1232):
                    sample.append(data[row * 1920 + col])
                    uv = SIZE + row // 2 * 1920 + col
                    sample.extend(data[uv:uv + 2])
            samples.append(sample)
        if proc.wait():
            raise ValueError('software decode failed')
    return samples


if __name__ == '__main__':
    codec = 'h264' if sys.argv[1:2] == ['--native-avc'] else 'hevc'
    native = codec == 'h264' or sys.argv[1:2] == ['--native']
    resume = native or sys.argv[1:2] == ['--resume']
    source, first, *others = sys.argv[2 if resume else 1:]
    ref = decode(source, codec)
    for run in [first, *others]:
        log = (Path(run) / 'run.log').read_text()
        if resume:
            count, missing = verify_resume(log, ref, native, codec)
            print(run, count, 'IRQs, 737 samples and PTS match, zero cookies', missing)
        else:
            print(run, verify(log, ref), 'IRQs, 720 frames match')
