import unittest

from tools.graphics.composer_trace import calls


TRACE = """TRACECLOCK local
TRACE 967
# entries-in-buffer/entries-written: 10/10   #P:8
T 10 110.000001 in 29 c0306201
T 12 110.000011 out 29
T 10 110.000022 out 29
T 10 110.000033 in 115
T 12 110.000044 in 73
T 10 110.003055 out 115
T 10 110.003080 in 29 c03864bc
T 10 110.003100 fence start
T 10 110.003109 fence end
T 10 110.015000 out 29
ENDTRACE
"""


class ComposerTraceTest(unittest.TestCase):
    def test_threads_and_partial_calls_at_capture_edges(self):
        op, = calls(TRACE)
        self.assertEqual(op['binder_return'], 110000022)
        self.assertEqual(op['sleep']['end']-op['sleep']['begin'], 3022)
        self.assertEqual(op['fences'], [9])
        self.assertEqual(op['end']-op['begin'], 11920)

    def test_clock_loss_and_pairing(self):
        for old,new in [('local','mono'), ('10/10','10/11'), ('10/10','11/11'),
                        ('out 115','out 29'), ('fence start','fence end'),
                        ('ENDTRACE',''), ('in 115','in 29 c03864bc\nT 10 110.000040 in 115')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                calls(TRACE.replace(old,new))

    def test_binder_return_is_thread_specific(self):
        op, = calls(TRACE.replace('T 10 110.000001','T 11 110.000001')
                     .replace('T 10 110.000022','T 11 110.000022'))
        self.assertIsNone(op['binder_return'])

    def test_ipc_and_sleep_dispatch(self):
        events = """IPC_V1
I 40 110.000003 send 33
I 10 110.000006 wake
I 10 110.000015 run
I 10 110.000019 recv 33
I 10 110.001200 wake
I 10 110.003040 run
"""
        trace = TRACE.replace('10/10', '16/16').replace('ENDTRACE',events+'ENDTRACE')
        op, = calls(trace)
        self.assertEqual(op['request'], dict(sender='40', send=110000003, recv=110000019,
                                             wake=110000006, run=110000015))
        self.assertEqual(op['sleep']['run']-op['sleep']['wake'], 1840)
        for old in ['I 10 110.000019 recv 33', 'I 40 110.000003 send 33']:
            op, = calls(trace.replace(old,old[:-1]+'4'))
            self.assertIsNone(op['request'])
        with self.assertRaisesRegex(ValueError, 'Binder order'):
            calls(trace.replace('110.000003', '110.000020'))
        op, = calls(trace.replace('110.000015 run', '110.000015 wake'))
        self.assertIsNone(op['request']['wake'])

    def test_already_waiting_binder_read(self):
        trace = TRACE.replace('10/10','11/11').replace('T 10 110.000001 in 29 c0306201',
            'IPC_V1\nI 40 110.000003 send 33\nI 10 110.000019 recv 33')
        op, = calls(trace)
        self.assertTrue(op['request']['partial'])
        self.assertEqual(op['request']['recv'], 110000019)
        op, = calls(trace.replace('recv 33', 'recv 34'))
        self.assertIsNone(op['request'])
