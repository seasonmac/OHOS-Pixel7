from unittest import TestCase
import contextlib,io
from score267 import analyze
class Clocks(TestCase):
    sample="""quickstep
PHASE 0 1000000 1500000 10 verified
PHASE 1 1500000 2000000 20 verified
PHASE 2 2000000 2500000 10 verified
RC=0
quickstep
TRACE
# entries-in-buffer/entries-written: 6/6
p 1.001000: gpu_frequency: state=202000 gpu_id=1
p 1.100000: clock_set_rate: gpu_util state=28 cpu_id=3
p 1.600000: clock_set_rate: gpu_util state=95 cpu_id=3
p 1.700000: gpu_frequency: state=400000 gpu_id=1
p 2.100000: clock_set_rate: gpu_util state=9 cpu_id=3
p 2.200000: gpu_frequency: state=202000 gpu_id=1
FINISHED"""
    def test_cross(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):analyze(self.sample)
        self.assertIn('[(202000, 200.0), (400000, 300.0)]',buf.getvalue())
        self.assertIn('[(202000, 300.0), (400000, 200.0)]',buf.getvalue())
    def test_missing(self):
        with self.assertRaises(ValueError):analyze(self.sample.replace('6/6','5/6'))
