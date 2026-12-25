import unittest
from tools.wifi.reconnect import analyze

LOG = """dns_us=900 tcp_us=600 error=0
20.00 baseline
disable=0
20.50 down
23.50 enable_request
enable=0
23.66 interface_up
30.41 route
30.53 gateway
same_gateway
dns_us=18000 tcp_us=22000 error=0
30.61 connected
COMPLETE
19.80 associated
20.21 radio_off
30.54 reassociated
same_ap
RC:0
active=1
up
0
"""


class ReconnectTest(unittest.TestCase):
    def test_timing(self):
        row = analyze(LOG)
        self.assertEqual(row['connected_ms'], 7110)
        self.assertEqual(row['interface_up_ms'], 160)
        self.assertFalse(row['over_8s'])
        self.assertTrue(analyze(LOG.replace('30.61', '33.61'))['over_8s'])

    def test_reject_incomplete(self):
        for a, b in [('RC:0','RC:4'), ('same_ap','unknown_ap'), ('same_gateway','changed_gateway'),
                     ('radio_off','other'), ('30.41','30.53 gateway\n30.41'), ('30.61','20.92'),
                     ('error=0','error=1'), ('active=1','active=0'), ('up\n0','dormant\n0')]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                analyze(LOG.replace(a,b))

    def test_periodic_window(self):
        from tools.wifi.reconnect import periodic
        raw = 'BEGIN 12-24 23:10:28\n'
        for i in range(1, 37):
            raw += f'SAMPLE {i} {i*5} up 0\nREPLY\ndns_us=1000 tcp_us=23000 error=0\n'
            if i % 3 == 0:
                raw += 'Current State: AWAKE\n'
        for minute in (9, 10, 11, 11, 12):
            raw += f'12-24 23:{minute:02d}:50.000   905 I SelfCure: Periodic Arp Detection success\n'
        raw += 'END 12-24 23:13:33\nCOMPLETE\nRC:0\n'
        self.assertEqual(periodic(raw)['checks'], 3)
        for old, new in [('23:12:', '23:14:'), ('success','failed'), ('REPLY','TIMEOUT'),
                         ('AWAKE','SLEEP'), ('up 0','down 0')]:
            with self.assertRaises(ValueError):
                periodic(raw.replace(old,new))


class WifiPhasesTest(unittest.TestCase):
    def test_driver_phases(self):
        from tools.wifi.radio import stages
        radio = """1.0 dhd_open: ENTER
23.6 dhd_open: ENTER
27.3 dhd_stop: ENTER
27.6 dhd_set_mac_address
27.61 dhd_open: ENTER
28.2 WLC_SCB_AUTHORIZE
28.4 DHCP REQUEST
29.2 DHCP REQUEST
30.2 DHCP ACK
30.21 DHCP ACK
"""
        row = stages(LOG, radio)
        self.assertNotIn('pfn_ms', row)
        scan = '''24.6 WLC_E_PFN_PARTIAL_RESULT
25.1 WLC_E_PFN_PARTIAL_RESULT
27.2 WLC_E_PFN_SCAN_COMPLETE
27.21 wl_cfgscan_notify_pfn_complete
'''
        traced = radio.replace('27.3 dhd_stop', scan+'27.3 dhd_stop')
        self.assertEqual(stages(LOG, traced)['pfn_ms'], {
            'open_to_first_result': 1000, 'result_span': 500,
            'last_result_to_complete': 2100, 'complete_to_stop': 100})
        for invalid in [traced.replace('27.2 WLC_E_PFN_SCAN_COMPLETE', '27.2 ESCAN ABORTED'),
                        traced.replace('27.21 wl_cfgscan_notify_pfn_complete', '27.21 WLC_E_PFN_SCAN_COMPLETE'),
                        traced.replace('25.1 WLC_E_PFN_PARTIAL_RESULT', '25.1 ESCAN ABORTED'),
                        '1.0 PM: suspend entry\n'+traced]:
            with self.assertRaises(ValueError):
                stages(LOG, invalid)
        active = '''24.9 wl_run_escan
27.2 SCAN COMPLETE
27.21 wl_notify_escan_complete
'''
        awake = radio.replace('27.3 dhd_stop', active+'27.3 dhd_stop')
        awake = awake.replace('28.2 WLC', '27.8 wl_run_escan\n27.9 SCAN COMPLETE\n28.2 WLC')
        extra = awake.replace('27.3 dhd_stop', '27.28 wl_run_escan\n27.3 dhd_stop')
        with self.assertRaises(ValueError):
            stages(LOG, extra)
        extra = extra.replace('27.6 dhd', '27.35 wl_notify_escan_complete\n27.6 dhd')
        self.assertEqual(stages(LOG, extra)['second_scan_to_stop_ms'], 20)
        self.assertEqual(stages(LOG, awake)['escan_ms'], {
            'open_to_run': 1300, 'run_to_complete': 2300, 'complete_to_stop': 100})
        from tools.wifi.history import scan
        first = '24.1 wl_run_escan\n24.2 SCAN COMPLETE\n24.21 wl_notify_escan_complete\n'
        miss = radio.replace('27.3 dhd_stop', first+active+'27.3 dhd_stop')
        miss += 'MISS 24.12\nCHANNELS 24.05 1\nCHANNELS 24.81 38\n'
        self.assertEqual(scan(LOG, miss, True, miss=True)['escan_ms']['gap'], 700)
        for bad in (miss.replace('24.81 38', '24.81 2'), miss.replace('24.81', '24.15'),
                    miss.replace('24.2 SCAN COMPLETE', '24.2 ESCAN ABORTED'), miss.replace('MISS', 'HISTORY')):
            with self.assertRaises(ValueError):
                scan(LOG, bad, True, miss=True)
        history = awake + 'HISTORY 24.10 scan queued\nCHANNELS 24.81 2\nCHANNELS 27.71 38\n'
        self.assertEqual(scan(LOG, history, True)['completed_after_reopen'], 1)
        moved = LOG.replace('same_ap', 'different_ap')
        self.assertIs(scan(moved, history, True)['same_ap'], False)
        unknown = LOG.replace('same_ap', 'unknown_ap')
        self.assertIsNone(scan(unknown, history, True)['same_ap'])
        with self.assertRaises(ValueError):
            stages(unknown, awake)
        with self.assertRaises(ValueError):
            scan(unknown+'same_ap\n', history, True)
        with self.assertRaises(ValueError):
            stages(moved, awake)
        for bad in (history.replace('24.81 2', '24.81 38'), history.replace('24.10', '19.10'),
                    history + 'CHANNELS 24.82 3\n'):
            with self.assertRaises(ValueError):
                scan(LOG, bad, True)
        for bad in [awake.replace('27.2 SCAN COMPLETE', '27.2 ESCAN ABORTED'),
                    awake.replace('24.9 wl_run_escan', '24.9 WLC_E_PFN_PARTIAL_RESULT')]:
            with self.assertRaises(ValueError):
                stages(LOG, bad)
        self.assertEqual(row['reopens'], 1)
        self.assertEqual(row['request_span_ms'], 800)
        self.assertEqual(row['phases_ms']['to_ack'], 1800)
        for old, new in [('27.6 ', '27.7 '), ('DHCP ACK', 'DHCP NAK'),
                         ('dhd_stop', 'unknown'), ('28.2', '22.0')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                stages(LOG, radio.replace(old, new))

    def test_wake(self):
        from tools.wifi.reconnect import wake
        ok = 'dns_us=4000 tcp_us=31000 error=0\n'
        raw = '1.0 SLEEP\n1.1 gateway\n'+ok+'1.2 connected\n'
        for n in range(10, 60, 10):
            raw += (f'{n}.0 SLEEP\n{n}.1 wake_request\n{n}.2 wake_return\n'+ok+
                    f'{n}.3 first_tcp\n{n}.5 gateway\n'+ok+
                    f'{n}.6 connected\n{n}.7 AWAKE\n{n+1}.0 SLEEP\n')
        raw += 'COMPLETE\nRC:0\nactive=1\nup\n0\n'
        self.assertEqual([r['first_tcp_ms'] for r in wake(raw)], [200]*5)
        for old, new in [('AWAKE', 'SLEEP'), ('10.0', '8.0'), ('error=0', 'error=1'),
                         ('active=1', 'active=0'), ('50.2', '50.9')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                wake(raw.replace(old, new, 1))


class AppReconnectTest(unittest.TestCase):
    def test_foreground_reply(self):
        from tools.wifi.check_app import measure
        app = """pid=10
x 10 10 I A01200/DevNet: wifi=1 epoch=1 t=15000
x 10 10 I A01200/DevNet: keep=true
x 10 10 I A01200/DevNet: reply epoch=1 attempt=1 start=15000 end=15500 status=200 dns=100
x 10 10 I A01200/DevNet: wifi=0 epoch=2 t=21000
x 10 10 I A01200/DevNet: wifi=1 epoch=3 t=30500
x 10 10 I A01200/DevNet: reply epoch=3 attempt=1 start=30502 end=31000 status=200 dns=101
devprobe0 0 10 12 1
Focus window: 12
"""
        self.assertEqual(measure(LOG, app, 3)['https_ms'], 7500)
        for old, new in [('epoch=3', 'epoch=1'), ('30502', '30400'), ('wifi=0', 'hidden'),
                         ('21000', '18000'), ('attempt=1', 'attempt=2'), ('200 dns', '500 dns'),
                         ('window: 12', 'window: 11'), ('keep=true', 'query error')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measure(LOG, app.replace(old, new), 3)
