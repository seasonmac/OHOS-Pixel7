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
