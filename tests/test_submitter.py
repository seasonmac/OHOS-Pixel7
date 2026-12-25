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
