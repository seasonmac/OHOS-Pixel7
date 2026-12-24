import unittest
from tools.graphics.present.av_sync import offsets, parse


def sample():
    data = ['pid=88','focused']
    prefix = 'date time 88 91 I A01200/DevPresent: '
    rows = ['gpu=Mali-G710 target=1080x2292','swap=1080x2292 format=37 images=4','audio_start=6']
    for n in [*range(12,481,12),481]:
        pos = n*800
        rows.append(f'audio={n} pos={pos} ns={round(pos*1e9/48000)} written={pos+4000} under=0')
    rows.append('audio_released')
    for i in range(0,480,12):
        rows.append(f'us[{i}]= '+' '.join(str(round(n*1e6/60)) for n in range(i+1,i+13)))
    rows.append('presented=480 period=16666666')
    data.extend(f'scan {round((n-1)*1e6/60)+5000} {n} 1000 800 {n+1000}' for n in range(40,481))
    data.extend(prefix+r for r in rows)
    return '\n'.join(data+['DONE',''])


class AVSyncTest(unittest.TestCase):
    def test_sign_and_units(self):
        self.assertEqual(offsets([(0,0),(100000,4800)],[(45000,4),(55000,4)]),[-5000,5000])
        result, _, gaps = parse(sample(),6)
        self.assertEqual(result,[5000]*390)
        self.assertEqual(len(gaps),479)

    def test_reject(self):
        text = sample()
        for a,b in [('under=0','under=1'),('audio=12 ','audio=13 '),('audio_released',''),
                    ('audio_start=6','audio_start=0'),('pos=9600 ','pos=0 '),
                    (' 480 1000',' 479 1000'),(' 250 1000',' -1 1000')]:
            with self.assertRaises(ValueError):
                parse(text.replace(a,b,1),6)
