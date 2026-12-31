import unittest
from tools.video.check import COLORS, phase, validate


class PlaybackTest(unittest.TestCase):
    def test_phase(self):
        for n, color in enumerate(COLORS):
            self.assertEqual(phase(bytes(color)), n)
        for pixel in [bytes(3), bytes([127]*3), b'']:
            with self.assertRaises(ValueError):
                phase(pixel)

    def test_arkui_codec_must_match_every_sample(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.video.check import check
        log = 'pid=12 codec=34\n'
        for i in range(7):
            log += (f'capture={i+1}\n{i*4} 0\nVmRSS: 1024 kB\n356: {i*120} 0 0 0 0 0 0 0 MFC-0\n'
                    'DEC Normal, HEVC Encoded Stream\nfd -> /dev/video6\n'
                    f'time 12 13 I A/DevVideo: position={i*4%24}\n'
                    'time 34 35 I FCodec: PantherMFC decoded 60 1920x1080\nsuccess: snapshot display\n')
        log += 'keep=false DevVideo: paused keep=true DevVideo: started DevVideo: position=1\nDONE\n'
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/'run.log').write_text(log)
            with patch('tools.video.check.subprocess.check_output', side_effect=list(map(bytes, COLORS+COLORS[:1]))):
                self.assertEqual(len(check(path, 'HEVC')), 7)
            with self.assertRaisesRegex(ValueError, 'MFC'):
                check(path)
            (path/'run.log').write_text(log.replace('HEVC', 'H264', 1))
            with self.assertRaisesRegex(ValueError, 'MFC'):
                check(path, 'HEVC')

    def test_cycle(self):
        log = 'capture=7 keep=false DevVideo: paused keep=true DevVideo: started DevVideo: position=3'
        rows = [(i*4, i*120, 100, i*4 % 24, i % 6) for i in range(7)]
        validate(rows, log)
        for broken in [rows[:-1], rows[:5]+rows[4:6], [(t,i,r,p,0) for t,i,r,p,_ in rows],
                       [(t,i//2,r,p,c) for t,i,r,p,c in rows]]:
            with self.assertRaises(ValueError):
                validate(broken, log)
        for key in ('paused', 'started', 'keep=false', 'keep=true'):
            with self.assertRaises(ValueError):
                validate(rows, log.replace(key, 'missing'))


class HevcTest(unittest.TestCase):
    def test_hevc_evidence(self):
        from tools.video.check_hevc import verify
        ref = [bytes([i % 256]) * 72 for i in range(720)]
        frames = ''.join(f'frame {i} {sample.hex()}\n' for i, sample in enumerate(ref))
        log = ('356: 132 0 0 0 0 0 0 0 MFC-0\nDEC Normal, HEVC Encoded Stream\nrc=0\n'
               + frames + 'decoded 720\n356: 865 0 0 0 0 0 0 0 MFC-0\nnum_inst: 0,\n')
        self.assertEqual(verify(log, ref), 733)
        for old, new in [('865 ', '135 '), ('HEVC', 'H264'), ('rc=0', 'rc=1'),
                         ('frame 47 ', 'frame 48 '), ('frame 5 05', 'frame 5 06'),
                         ('num_inst: 0', 'num_inst: 1'), ('frame 719 ', '')]:
            with self.assertRaises(ValueError):
                verify(log.replace(old, new), ref)

    def test_resume_timeline(self):
        from tools.video.hevc_packets import timeline
        packets = [{'pts_time': i / 30, 'flags': 'K' if i % 30 == 0 else '_'} for i in range(720)]
        sizes = [300] * 720
        with self.assertRaises(ValueError):
            timeline(packets, sizes)
        packets[1], packets[3] = packets[3], packets[1]
        self.assertEqual(timeline(packets, sizes)[1], (300, 100000))
        packets[359], packets[361] = packets[361], packets[359]
        with self.assertRaises(ValueError):
            timeline(packets, sizes)

    def test_resume_pts_and_pictures(self):
        from tools.video.check_hevc import verify_resume
        ref = [bytes([i % 256]) * 72 for i in range(720)]

        def rows(start, end, native=False):
            return ''.join(f'stamp {i} {i*1000000//30 if native else round(i*1000000/30)} {int(i != 3)}\nframe {i} {ref[i].hex()}\n'
                           for i in range(start, end))

        log = ('356: 0 0 0 0 0 0 0 0 MFC-0\nDEC Normal, HEVC Encoded Stream\nrc=0\n'
               + rows(0, 377) + 'interrupt sent=383 received=377\nreopen 360\n' + rows(360, 720)
               + 'decoded 360\n356: 762 0 0 0 0 0 0 0 MFC-0\nnum_inst: 0,\n')
        self.assertEqual(verify_resume(log, ref), (762, [3]))
        def segment(start, end):
            return (f'native start={start} config=2424 prefix=00000001\n'
                    f'native sample=123 pts={start*1000000//30} flags=10 prefix=00000001\n'
                    + rows(start, end, True))

        native = log.replace(rows(0, 377), segment(0, 377)).replace(
            rows(360, 720), segment(360, 720) + 'native eos\n')
        self.assertEqual(verify_resume(native, ref, native=True), (762, [3]))
        for old, new in [('native eos', 'native eos\nnative eos'), ('config=2424', 'config=0'),
                         ('pts=12000000', 'pts=11999999'), ('stamp 2 66666', 'stamp 2 66667')]:
            with self.assertRaises(ValueError):
                verify_resume(native.replace(old, new), ref, native=True)
        for old, new in [('sent=383', 'sent=377'), ('reopen 360', 'reopen 361'),
                         ('stamp 3 100000', 'stamp 3 0'), ('frame 377 79', 'frame 377 80'),
                         ('stamp 719', 'stamp 718'), ('decoded 360', 'decoded 359')]:
            with self.assertRaises(ValueError):
                verify_resume(log.replace(old, new), ref)
