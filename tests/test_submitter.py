import unittest

from tools.graphics.submitter import inspect_gap, timeline


def request(base, key):
    return f"""T 15 1.{base:06d} in 29 c0306201
I 10 1.{base+1:06d} send {key} 15
I 20 1.{base+5:06d} recv {key}
I 20 1.{base+15:06d} reply
T 15 1.{base+20:06d} out 29
"""


TRACE = ('REPLIES_V1\n' + request(10, 123) + '''T 15 1.000035 in 98
I 15 1.000050 wake
I 17 1.000051 run
I 15 1.000090 run
T 15 1.000091 out 98
''' + request(100, 124) + request(150, 125))


class SubmitterTest(unittest.TestCase):
    def test_prior_transaction_and_wakeup(self):
        data = timeline(TRACE, '15')
        gap = inspect_gap(data, 1000011, 1000151, 1000060)
        self.assertEqual(gap['phase'], '98')
        self.assertEqual((gap['ready'], gap['scheduled']), (-10, 30))
        self.assertEqual(gap['intermediate_received'], 45)
        self.assertEqual(gap['intermediate_replied'], 55)
        for pulse, phase in [(20, 'previous_submission'), (110, 'intermediate_request'),
                             (200, 'already_sent')]:
            self.assertEqual(inspect_gap(data, 1000011, 1000151, 1000000+pulse)['phase'], phase)

    def test_reject_wrong_thread_or_ambiguous_response(self):
        with self.assertRaises(ValueError):
            inspect_gap(timeline(TRACE, '17'), 1000011, 1000151, 1000100)
        for new in ['I 22 1.000115 reply', 'I 20 1.000114 reply\nI 20 1.000115 reply']:
            data = timeline(TRACE.replace('I 20 1.000115 reply',new), '15')
            self.assertNotIn('replied', data[0][1000101])


class PresentSubmitTest(unittest.TestCase):
    def test_receiver_sleep_and_sender_wait(self):
        from tools.graphics.present.submit_check import classify
        data = timeline(TRACE, '15')
        prev = dict(request=dict(sender='10', send=1000011))
        cur = dict(request=dict(sender='10', send=1000151, recv=1000155, wake=None),
                   sleep=dict(begin=1000160, wake=1000170, run=1000200, end=1000201),
                   begin=1000204)
        for pulse, side in [(60, 'sender'), (152, 'dispatch'), (158, 'setup'),
                            (165, 'sleep'), (180, 'sleep'), (210, 'atomic')]:
            item = classify(data, prev, cur, 1000000+pulse)
            self.assertEqual(item['side'], side)
            self.assertEqual('ready' in item, pulse in (60, 180))

    def test_partial_cpu_metadata(self):
        from tools.graphics.present.submit_check import scheduling
        text = 'CPU 15 1.000050 wake 120 006\nCPU 15 1.000090 run 120 007 100\n'
        events = scheduling(TRACE+text)
        self.assertEqual(events['15', 1000050, 'wake'], [120, 6])
        self.assertIsNone(events['17', 1000051, 'run'])
        with self.assertRaises(ValueError):
            scheduling(TRACE+text.replace('006', '006 110'))

    def test_priority_guard(self):
        from tools.graphics.present.pacing import check_priority
        raw = ('PRIORITY 1038 1438 110\nSAMPLE 1\nSAMPLE 2\nPRIORITY_END 110\n'
               'PRIORITY_RESTORED 1038 1438 120\n')
        self.assertEqual(check_priority(raw, '1038', 110), '1438')
        for bad in (raw.replace('120', '110'), raw.replace('1438', '14', 1),
                    raw.replace('END 110', 'END 120'), raw.replace('SAMPLE 2', 'missing')):
            with self.assertRaises(ValueError):
                check_priority(bad, '1038', 110)

    def test_all_wakes_including_fast_and_missing_metadata(self):
        from tools.graphics.present.submit_check import scheduling_rows, summarize_wakes
        frames = [dict(tid='3', begin=10, end=30000, request=dict(wake=5, run=7),
                       sleep=dict(wake=12, run=12013))]
        cpu = {('3', 5, 'wake'): [120, 6], ('3', 7, 'run'): [110, 7, 100],
               ('3', 12, 'wake'): [110, 6], ('3', 12013, 'run'): None,
               ('4', 30, 'wake'): [110, 5], ('4', 31, 'run'): [110, 6, 120]}
        rows = scheduling_rows(frames, cpu, '4', [(3, 6), (30, 31), (30000, 30001)])
        summary = summarize_wakes(rows)
        self.assertEqual(len(rows), 3)
        self.assertEqual(summary['request']['wake'], {120: 1})
        self.assertEqual(summary['request']['run'], {110: 1})
        self.assertEqual(summary['sleep']['run'], {None: 1})
        self.assertEqual(summary['sleep']['over_10ms'], 1)
        self.assertEqual(summary['sender']['delay']['p95_us'], 1)

    def test_affinity_guard(self):
        from tools.graphics.present.pacing import check_mask
        log = ('MASK 913 3f 11 12\nSAMPLE 1\nSAMPLE 2\nMASK_END 913 3f 11 12\n'
               'MASK_RESTORED 913 ff 11 12\n')
        self.assertEqual(check_mask(log, '3f'), ('913','11','12'))
        video = log.replace('SAMPLE 1', 'capture=start').replace('SAMPLE 2', 'capture=end')
        self.assertEqual(check_mask(video, '3f', 'capture=start', 'capture=end'), ('913','11','12'))
        with self.assertRaises(ValueError):
            check_mask(video.replace('capture=end', '') + 'capture=end', '3f', 'capture=start', 'capture=end')
        for bad in (log.replace('ff', '3f'), log.replace('913', '914', 1),
                    log.replace('11 12', '11 11'), log.replace('11 12', '11 13', 1),
                    log.replace('SAMPLE 2', 'dropped')):
            with self.assertRaises(ValueError):
                check_mask(bad, '3f')
