from pathlib import Path
import subprocess
import unittest

AWK = Path(__file__).resolve().parents[1] / "tools/audio/pcm.awk"


def write(tid, rc):
    return (f"host-{tid} sys_enter: NR 29 (7, 40184150\n"
            f"host-{tid} 1.000: sys_exit: NR 29 = {rc}\n")


def check(active, idle="", counts="4/4"):
    if active:
        for i in range(102):
            active += write(12, 0).replace("1.000:", f"{1.05+i*0.05:.3f}:")
    trace = ("phase idle 7\n# entries-in-buffer/entries-written: 0/0\n" + idle +
             "phase active 7\n" + "callbacks=1\n"*6 +
             f"# entries-in-buffer/entries-written: {counts}\n" + active + "COMPLETE\n")
    return subprocess.run(["awk", "-f", str(AWK)], input=trace, text=True,
                          capture_output=True).returncode


class PcmTest(unittest.TestCase):
    def test_recovered(self):
        self.assertEqual(check(write(11, -11) + write(11, 0)), 0)

    def test_unresolved_or_hard_error(self):
        for rc in [-11, -5]:
            self.assertNotEqual(check(write(11, rc)*2 + write(12, 0)), 0)

    def test_inconclusive(self):
        self.assertNotEqual(check(write(11, 0), idle=write(11, 0)), 0)
        self.assertNotEqual(check(write(11, 0), counts="2/4"), 0)
        self.assertNotEqual(check(""), 0)
