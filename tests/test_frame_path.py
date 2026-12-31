import unittest

from tools.video.check_frame_path import panel_stats, stages


class FramePathTest(unittest.TestCase):
    @staticmethod
    def fixture():
        lines = ['pid=42']
        for stage in ('codec', 'swap'):
            records = []
            for i in range(720):
                pts = round(i*1000000/30)
                now = 1000000 + pts
                if stage == 'codec':
                    fields = (i+1, pts, now-90000, now, now+1000)
                else:
                    fields = (i+1, 0, now+900, now+2000, now+8000)
                records.append(','.join(map(str, fields)))
                if len(records) == 10:
                    lines.append('date time 42 51 I tag/FramePath: ' + stage + ' ' + ' '.join(records))
                    records = []
        return '\n'.join(lines)

    def test_match_by_pts(self):
        log = self.fixture()
        path = stages(log)
        self.assertEqual(len(path), 720)
        self.assertEqual(path[31], (1910000, 2000000, 2001000, 2000900, 2002000, 2008000))
        for src, dst in [('codec 11,', 'codec 21,'), ('swap 1,', 'swap 2,'),
                         ('42 51', '43 51'), ('1000900', '990000'),
                         ('2,33333,', '2,33330,'), ('FramePath: codec', 'FramePath: unknown')]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                stages(log.replace(src, dst, 1))

    def test_measured_refresh_is_independent_of_request(self):
        text = 'active=90\nte=1 time=100.0\nactive=90\nte=1021 time=117.0\nrestored=90\n'
        self.assertEqual(panel_stats(text, '90'), 60)
        for bad in (text.replace('restored=90', ''), text.replace('active=90', 'active=60', 1),
                    text.replace('117.0', '100.0')):
            with self.assertRaises(ValueError):
                panel_stats(bad, '90')
