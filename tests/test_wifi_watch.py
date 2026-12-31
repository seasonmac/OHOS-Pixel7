import runpy
from pathlib import Path
import unittest

watch = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/wifi/watch.py'))


class WifiWatch(unittest.TestCase):
    def test_live_routes(self):
        route = 'wlan0 00000000 0101A8C0 0003 0 0 0 00000000'
        self.assertEqual(watch['gateway'](route), '192.168.1.1')
        self.assertIsNone(watch['gateway'](route.replace('wlan0','rmnet0')))
        self.assertIsNone(watch['gateway'](route.replace('0003','0002')))
        with self.assertRaises(ValueError):
            watch['gateway'](route+'\n'+route.replace('0101','0201'))

    def test_independent_results(self):
        record = 'LINK 60.1 up 0 100 200\nRESOLVE 0 1 0 800\nGW no_reply'
        row = watch['parse'](record)
        self.assertEqual((row['gateway'],row['resolver']),('no_reply','resolved'))
        row = watch['parse'](record.replace('0 1 0 800','-3 0 0 900').replace('no_reply','reply'))
        self.assertEqual((row['gateway'],row['resolver']),('reply','lookup_error'))
        with self.assertRaises(ValueError):
            watch['parse'](record.split('GW')[0])

    def test_command_constraints(self):
        for name in ('-n', 'localhost;id', 'a/b', 'a\nb'):
            with self.assertRaises(ValueError):
                watch['sample_command'](None,'resolve',name)
