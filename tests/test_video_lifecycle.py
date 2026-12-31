import unittest

from tools.video.lifecycle import timeline


class TimelineTest(unittest.TestCase):
    def test_midnight_and_missing_callbacks(self):
        run = 'state=AWAKE app=10 codec=20\nlaunch 1 23:59:59.500\nobserved 1 00:00:06.000\n'
        for i in range(2, 6):
            run += f'launch {i} 00:0{i}:00.000\nobserved {i} 00:0{i}:07.000\n'
        log = ('12-25 23:59:57.100 10 10 I A/DevLife: hide\n'
               '12-25 23:59:59.599 10 10 I A/DevLife: stage=2\n'
               '12-25 23:59:59.605 11 11 I A/DevLife: show\n'
               '12-26 00:00:00.005 10 10 I A/DevLife: [abc, 123] want\n'
               '12-26 00:00:07.111 10 10 I A/DevVideo: started\n'
               '12-26 00:03:00.090 10 10 I A/DevVideo: started\n')
        rows = dict(timeline(run, log))
        self.assertEqual(rows['1'], [(99, 'stage=2'), (505, 'want')])
        self.assertEqual(rows['2'], [])
        self.assertEqual(rows['3'], [(90, 'started')])
        for invalid in [run.replace('launch 2', 'launch 1'), run + 'state=SLEEP app=11 codec=20\n',
                        run.replace('00:00:06', '00:00:45')]:
            with self.assertRaises(ValueError):
                list(timeline(invalid, log))

    def test_swipe_requires_page_and_progress_without_new_want(self):
        from tools.video.lifecycle import swipe_timings
        run = 'state=AWAKE app=10 codec=20\n'
        history = '12-25 00:00:00.000 10 10 I A/DevLife: hide\n'
        for n in range(1, 6):
            run += (f'wake {n} 00:0{n}:00.000 delay=3 action=swipe\n'
                    f'launch {n} 00:0{n}:04.000\nNo Error\nobserved {n} 00:0{n}:13.000\n')
            for t, label in enumerate(['stage=2', 'show', 'foreground', 'started', 'position=4']):
                history += f'12-25 00:0{n}:06.{t}00 10 10 I A/DevLife: {label}\n'
        self.assertEqual(swipe_timings(run, history), [(4000, 2000, 2100, 2300)]*5)
        for label in ['show', 'stage=2', 'started', 'foreground', 'position=4']:
            with self.assertRaises(ValueError):
                swipe_timings(run, history.replace(label, 'missing', 1))
        with self.assertRaises(ValueError):
            swipe_timings(run, history + '12-25 00:03:06.999 10 10 I A/DevLife: want\n')
        with self.assertRaises(ValueError):
            swipe_timings(run.replace('No Error', 'start ability successfully.', 1), history)
