"""Verify actual direct playback and the independent native test matrix."""
from pathlib import Path
import re
import sys

def video_stats(text):
    matches = re.findall(r'yuvTextures=(\d+) videoImports=(\d+) videoUploads=(\d+)', text)
    if len(matches)!=1:
        raise ValueError('missing or ambiguous video counters')
    total, imported, uploaded = map(int, matches[0])
    if uploaded or imported!=total:
        raise ValueError('YUV upload or inconsistent counters')
    return imported

def check_playback(before, playing, after):
    a,b,c = map(video_stats, (before, playing, after))
    if not a<b<c:
        raise ValueError('no ongoing plane imports')
    return c-a

def matrix(text):
    blocks = {item.splitlines()[0]:item.splitlines()[1:] for item in text.split('args=')[1:]}
    for args in ['resize full es2','resize full']:
        lines=blocks[args]
        if lines[-1]!='rc=0' or 'verified 32 windows' not in lines:
            raise ValueError(args)
        for frame in range(32):
            size='2400x1080' if (frame+1)//4%2 else '1080x2400'
            if f'frame={frame} buffer={size} surface={size} expected={size}' not in lines:
                raise ValueError(f'{args} frame {frame}')
    for size in ('1080 2400','2400 1080','1920 1080','720 1280','1284 724'):
        lines=blocks['probe '+size]
        if lines[-1]!='rc=0' or lines.count('draw=0')!=8 or 'verified 8 frames' not in lines:
            raise ValueError(size)
    for w,h in [(1280,720),(1920,1080),(1080,2400),(854,480)]:
        lines=blocks[f'testvideo {w} {h}']
        if lines[-1]!='rc=0' or f'verified NV12/NV21 {w}x{h} pitch={(w+63)&~63} 8 frames' not in lines:
            raise ValueError((w,h))

if __name__=='__main__':
    folder = Path(sys.argv[1])
    matrix((folder/'systemtests').read_text())
    print('direct video imports during playback:',check_playback(
        (folder/'check').read_text(),Path(sys.argv[2]).read_text(),(folder/'end').read_text()))
