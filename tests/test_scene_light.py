from datetime import datetime, timedelta
import unittest

from tools.power.scene import score


def fixture():
    lines = ['pid=42', 'anchor 1000 12-25 07:26:20', 'DeviceBrightness=179',
             'Display Id=0 State=0 Discount=1.0 Brightness=179', 'Auto Adjust Brightness: OFF']
    start = datetime(2000,12,25,7,26,20)
    tag = ' 42 42 I A01200/DevProbe: '
    lines += ['date time'+tag+event for event in
              ('opt pattern scene','opt area 108 1080 2292','load status=0')]
    for n in range(20):
        lines.append('panel=2521')
        x = 0 if n in (0,19) else 89 if n in (1,18) else n
        for j in range(5):
            ms = 1300+j*200
            t = n*2500+ms
            clock = (start+timedelta(milliseconds=t)).strftime('%m-%d %H:%M:%S.%f')
            lines.append(clock+tag+f'opt light {n} {ms} {t} {x+1}')
            stamp = 1000000000+n*2500000+j*500000
            mean = x if n in (0,1,18,19) else x+5
            lines.append(f'scene {stamp} 2521 {x} {mean} 100')
    return '\n'.join(lines+['date time'+tag+'opt stop 20'])


class SceneTest(unittest.TestCase):
    def test_weighted(self):
        result = score(fixture())
        self.assertEqual(result['weighted'],0)
        self.assertEqual(result['global_mean'],5)
        self.assertEqual(result['read_p95_us'],100)

    def test_reject(self):
        for old,new in [('108 1080','0 1080'),('1000000000 2521','1000000000 418'),
                        ('07:26:20','07:26:22'),(' 89 89 100',' 80 80 100'),
                        ('scene 1005000000','scene 1000000000')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                score(fixture().replace(old,new))


class NativeScene(unittest.TestCase):
    def test_stride_channels_and_position(self):
        import shutil
        import subprocess
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory

        if not shutil.which('cc'):
            self.skipTest('host C compiler unavailable')
        with TemporaryDirectory() as work:
            exe = Path(work)/'scene-test'
            subprocess.run([sys.executable, 'tools/power/scene_calibration.py',
                            Path(work)/'calibration.h'], check=True)
            subprocess.run(['cc','-Itools/power','-I'+work,'-std=c11','-x','c','-','-o',exe],
                           input=r'''
#include "scene_model.h"
#include <assert.h>
#include <math.h>

static uint32_t pixels[2292][1088];
int main(void) {
    double avg;
    const double *levels[] = {LEVEL_2521, LEVEL_418, LEVEL_96};
    for (int l=0; l<3; ++l) {
        const double *lut=levels[l];
        assert(color(lut,0xFF000000)==0);
        assert(color(lut,0xff)==lut[5]);
        assert(color(lut,0xff00)==lut[10]);
        assert(color(lut,0xff0000)==lut[15]);
        for (int y=0; y<2292; ++y)
            for (int x=0; x<1088; ++x)
                pixels[y][x]=x<1080 ? 0xffffff : 0;
        double full=leakage(&pixels[0][0],1088,lut,&avg);
        assert(fabs(full-lut[0])<0.001 && fabs(avg-full)<0.001);
        for (int y=0; y<280; ++y)
            for (int x=400; x<650; ++x) pixels[y][x]=0;
        double masked=leakage(&pixels[0][0],1088,lut,&avg);
        assert(masked<0.1*full && avg>0.9*full);
    }
}
''', text=True, check=True)
            subprocess.run([exe], check=True)
