import unittest

from tools.gnss.session_result import result


class SessionResult(unittest.TestCase):
    def test_restored_is_not_a_fix(self):
        idle = 'standby_pin=0 request=0 refs=0 messages=0 errors=0'
        sample = '\n'.join(['boot', idle, 'ISOLATED', 'init=0', 'mode=0', 'start=0', 'stop=0',
                            'cleanup=1 elapsed_ms=10000 location_reports=1 valid=1 first_fix_ms=501 abi_errors=0 outside_session=0',
                            'client_exit=0', 'daemon_exit_gpsd=124', 'daemon_exit_lhd=124', 'STOPPED', idle, 'RESTORED'])
        self.assertEqual(result(sample), 'valid=1 first_fix_ms=501')
        normal = sample.replace('daemon_exit_gpsd=124', 'after_cleanup=gpsd\ndaemon_exit_gpsd=0')
        self.assertEqual(result(normal), result(sample))
        for invalid in [normal.replace('after_cleanup=gpsd', 'OnChipReset'),
                        normal.replace('after_cleanup=gpsd', ''),
                        normal.replace('ISOLATED', 'ISOLATED\nOnChipReset')]:
            with self.assertRaises(ValueError):
                result(invalid)
        for key in ['mode=0', 'start=0', 'daemon_exit_gpsd=124', 'abi_errors=0',
                    'valid=1', 'location_reports=1', 'RESTORED', 'ISOLATED']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                result(sample.replace(key, ''))

    def test_system_loader(self):
        from tools.gnss.session_result import inspect
        idle = 'standby_pin=0 request=0 refs=0 messages=0 errors=0'
        log = '\n'.join(['boot', idle, 'ISOLATED', 'session_seconds=10', 'GNSS_ADAPTER=1',
                         'adapter_loader=system table_size=96', 'init=0', 'mode=0', 'start=0',
                         'gps_status=3 since_init_ms=10', 'gps_status=1 since_init_ms=11',
                         'gps_status=2 since_init_ms=10010', 'gps_status=4 since_init_ms=10011',
                         'stop=0', 'cleanup=1 elapsed_ms=10011 status=4 sv_reports=9 peak_sv=0 '
                         'location_reports=0 valid=0 first_fix_ms=-1', 'client_exit=19',
                         'after_cleanup=gpsd', 'after_cleanup=lhd', 'daemon_exit_gpsd=0',
                         'daemon_exit_lhd=124', 'STOPPED', idle, 'RESTORED'])
        self.assertEqual(inspect(log, True)['sv_reports'], '9')
        with self.assertRaisesRegex(ValueError, 'no valid location'):
            result(log, True)
        with self.assertRaises(ValueError):
            inspect(log, False)
        for before, after in [('system', 'direct'), ('size=96', 'size=88'), ('gps_status=1', 'gps_status=4'),
                              ('sv_reports=9', 'sv_reports=0'), ('stop=0', 'stop=-1'),
                              ('cleanup=1', 'cleanup=0'), ('after_cleanup=lhd', ''), ('RESTORED', ''),
                              ('GNSS_ADAPTER=1', ''), ('client_exit=19', 'client_exit=17'),
                              ('since_init_ms=11', 'since_init_ms=5'), ('valid=0', 'valid=1'),
                              ('client_exit=19', 'client_exit=0'), ('elapsed_ms=10011', 'elapsed_ms=5')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                inspect(log.replace(before, after), True)
