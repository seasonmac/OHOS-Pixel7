import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.audio.speaker_hap import check


class StreamTest(unittest.TestCase):
    def test_controls(self):
        raw = (Path(__file__).parent/'fixtures/stream.txt').read_text()
        row = check(raw, True)
        self.assertEqual((row['drain'],row['stop_drops']), ('rejected',0))
        skipped = '\n'.join(line for line in raw.splitlines() if '[DrainAudioStreamInner]' not in line)
        self.assertEqual(check(skipped, True)['drain'], 'skipped')
        for old,new in [('held state=5 frames=147114','held state=5 frames=147115'),
                        ('volume=0.25','volume=0.5'),('media=10','media=9'),
                        ('type=2','type=7'), ('drops=0','drops=1'),
                        ('Illegal state:5','Illegal state:4'), ('Stop SUCCESS','Stop FAILED'),
                        ('released media','released other'),('R SPK: On','R SPK: Missing')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(raw.replace(old,new,1), True)

    def test_stop_guard(self):
        self.assertIn('foundation/multimedia/audio_framework 0080-audio-paused-stop.patch',
                      Path('patches/series').read_text().splitlines())
        patch = Path('patches/0080-audio-paused-stop.patch').read_text().split('@@ bool RendererInClientInner::StopAudioStream()\n')[1]
        block = '\n'.join(line[1:] for line in patch.splitlines() if not line.startswith('-'))
        code = '''
#include <cassert>
#include <mutex>
enum State {RUNNING, PAUSED, STOPPED};
struct Stream {
    bool offloadEnable_;
    struct {bool isStatic;} rendererInfo_;
    State state_;
    std::mutex statusMutex_, writeMutex_;
    int drains = 0;
    void DrainAudioStreamInner(bool stop) { assert(stop && state_ == RUNNING); drains++; }
    void stop() {
''' + block + '''
        assert(statusLock.owns_lock());
        assert(lock.owns_lock() == (!offloadEnable_ && !rendererInfo_.isStatic));
    }
};
int main() {
    for (int mask=0; mask<4; ++mask) {
        for (auto state : {RUNNING, PAUSED, STOPPED}) {
            Stream s{};
            s.state_=state;
            s.offloadEnable_=mask&1;
            s.rendererInfo_.isStatic=mask&2;
            s.stop();
            assert(s.drains == (state == RUNNING && !mask));
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp)/'guard'
            subprocess.run(['c++','-std=c++17','-x','c++','-','-o',binary], input=code, text=True, check=True)
            subprocess.run([binary], check=True)
