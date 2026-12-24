"""Compare MFC presentation-order samples against software decode of the source MP4."""
from pathlib import Path
import subprocess
import sys

SIZE = 1920 * 1080


def verify(log, reference):
    lines = log.splitlines()
    irq = [sum(map(int, line.split()[1:9])) for line in lines if line.endswith('MFC-0')]
    if (len(irq) != 2 or irq[1] - irq[0] < 720 or 'DEC Normal, HEVC Encoded Stream' not in log
            or 'rc=0' not in lines or 'decoded 720' not in lines or 'num_inst: 0,' not in lines[-1]):
        raise ValueError('missing MFC evidence or incomplete release')
    frames = [line for line in lines if line.startswith('frame ')]
    if len(frames) != 720 or len(reference) != 720:
        raise ValueError('frame count')
    for idx, (frame, expected) in enumerate(zip(frames, reference)):
        if len(expected) != 72 or frame != f'frame {idx} {expected.hex()}':
            raise ValueError(f'mismatch at frame {idx}')
    return irq[1] - irq[0]


def decode(path):
    samples = []
    with subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-c:v', 'hevc',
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
    _, source, first, *others = sys.argv
    ref = decode(source)
    for run in [first, *others]:
        print(run, verify((Path(run) / 'run.log').read_text(), ref), 'IRQs, 720 frames match')
