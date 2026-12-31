import unittest
from tools.wifi.under_load import check


class UnderLoadTest(unittest.TestCase):
    def test_window(self):
        render = 'pid=18\nsample 1 10 270\nsample 60 300 275\npresented=18000 period=16600000\nDONE\n'
        wifi = 'pid=18\n'+''.join(f'probe {i} {i+50} up 0 {i}\n' for i in range(1,121))+'DONE\n'
        self.assertEqual(check(wifi,render)['p95_ms'],114)
        self.assertEqual(check(wifi.replace('up 0 1\n','up 0 timeout\n'),render)['timeouts'],1)
        for a,b in [('pid=18','pid=17'),('DONE',''),('probe 1 51','probe 1 5'),
                    ('probe 2 52','probe 2 301'),('up 0','up 1'),('up','down')]:
            with self.assertRaises(ValueError):
                check(wifi.replace(a,b,1),render)
