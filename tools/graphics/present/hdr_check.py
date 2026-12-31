"""Inspect SDR/PQ/HLG window, buffer and DRM observations without asserting panel HDR."""
import argparse
from pathlib import Path
import re
from statistics import median
import subprocess

if __package__:
    from .check import need, resume, stats, times, wake_states
else:
    from check import need, resume, stats, times, wake_states

# VkColorSpaceKHR, OH_NativeBuffer_ColorSpace full and display aliases, metadata type.
SPACES = {'sdr': (0, 11, 25, None), 'pq': (1000104008, 5, 31, 1), 'hlg': (1000104010, 4, 30, 0)}


def metadata(lines, mode, wake):
    vk, full, display, kind = SPACES[mode]
    count = 2 if wake else 1
    need(lines.count('extensions space=1 metadata=1') == count, 'extensions')
    need(lines.count('metadata called') == (count if kind is not None else 0), 'metadata call')
    observations = [line for line in lines if line.startswith('frame=')]
    frames = [0]*count + [480]
    need(len(observations) == len(frames), 'window observations')
    for frame, line in zip(frames, observations):
        need(line in [f'frame={frame} space={vk} expected={full} native={x} rc=0'
                      for x in (full, display)], 'window color space')
    last, = [line for line in lines if line.startswith('last ')]
    result = re.fullmatch(r'last fmt=34 space=(\d+) colorRc=(\d+) type=(-?\d+) typeRc=(\d+) bytes=(\d+) staticRc=(\d+)(?: match=([01]))?', last)
    need(result, 'no final 10-bit buffer')
    space, color_rc, typ, type_rc, size, static_rc = map(int, result.groups("0")[:6])
    color_ok = color_rc == 0 and space in (full, display)
    if kind is None:
        return color_ok, None
    return color_ok, type_rc == static_rc == 0 and typ == kind and size == 48 and result[7] == "1"


def inspect(path, mode, wake, images=4):
    raw = (path/'render.log').read_text()
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    if wake:
        wake_states(raw)
        timeline, restored = resume(raw, 64, images)
    else:
        timeline, restored = raw, None
    _, first, groups = times(timeline, 64, images)
    rss, = re.findall(r'^VmRSS:\s+(\d+) kB$', raw, re.M)
    vsync = stats(groups[1])
    print(path.name, 'render_first_us', first, 'resume_show_to_first_ms', restored,
          'rss_kib', rss, 'vsync_p95_us', vsync['p95_us'],
          'over_25ms', f"{vsync['long_25ms']}/{vsync['n']}")
    logs = re.findall(r'^\S+\s+\S+\s+' + pid + r'\s+\d+ I A01200/DevHDR: (.+)$', raw, re.M)
    caps, = [s for s in logs if s.startswith('display formats=')]
    color, hdr = metadata(logs, mode, wake)
    drm = (path/'drm.log').read_text()
    formats = re.findall(r'^\s*format=(\w+)', drm, re.M)
    bpc = re.findall(r'^\s*bpc=([1-9]\d*)$', drm, re.M)
    need(formats and bpc, 'missing DRM observation')
    data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path/'frame.jpeg',
                                    '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
    need(len(data) == 1080*2400*3, 'capture size')
    levels = []
    for x in range(108, 1080, 216):
        values = [data[3*(y*1080+j)+k] for y in range(1192,1208)
                  for j in range(x-8,x+8) for k in range(3)]
        need(max(values)-min(values) <= 8, 'uneven gray block')
        levels.append(int(median(values)))
    need(all(b > a for a,b in zip(levels, levels[1:])), 'missing gradient')
    print(path.name, caps, 'gray', levels, 'buffer_color_ok', color, 'hdr_metadata_ok', hdr,
          'DRM', formats, 'bpc', bpc)
    return levels, color and hdr is not False


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    complete = True
    for scenario in ('steady', 'wake'):
        results = [inspect(args.root/(scenario+'-'+mode), mode, scenario == 'wake') for mode in SPACES]
        complete &= all(result[1] for result in results)
        levels = [result[0] for result in results]
        print(scenario, 'identical gray codes', levels[0] == levels[1] == levels[2])
    if not complete:
        raise SystemExit('Buffer metadata validation failed. Panel HDR remains unverified.')
    print('Buffer metadata validated. Panel HDR requires separate verification.')
