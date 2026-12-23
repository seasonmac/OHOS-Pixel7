import unittest
from trace_power import intervals, ioctls


class PowerTraceTest(unittest.TestCase):
    def test_interleaved_ioctls(self):
        lines = [
            "ipc-4 ( 902) [001] ..... 1.200: sys_enter: NR 29 (8, ffffffffc01064ab, 0)",
            "ipc-7 ( 902) [002] ..... 1.210: sys_enter: NR 29 (8, c03864bc, 0)",
            "ipc-4 ( 902) [001] ..... 1.300: sys_exit: NR 29 = 0",
            "ipc-7 ( 902) [002] ..... 1.310: sys_exit: NR 29 = -1",
        ]
        self.assertEqual(list(ioctls(lines)), [(1.2,1.3,0xc01064ab,0),(1.21,1.31,0xc03864bc,-1)])

    def test_nested_spans(self):
        labels = ["B|1066|RenderFrame|", "B|1066|PantherVK screen buffer release wait", "E|1066|", "E|1066|"]
        rows = list(intervals(f"rt-3 ( 1066) [001] ..... 1.{i}: tracing_mark_write: {label}"
                              for i, label in enumerate(labels)))
        self.assertEqual(rows[0][:3], (1.1,1.2,'1066'))
        self.assertEqual(rows[1][:3], (1.0,1.3,'1066'))
