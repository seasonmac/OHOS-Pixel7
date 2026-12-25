import unittest

from tools.gnss.session_result import result


class SessionResult(unittest.TestCase):
    def test_restored_is_not_a_fix(self):
        idle = 'standby_pin=0 request=0 refs=0 messages=0 errors=0'
        sample = '\n'.join(['boot', idle, 'ISOLATED', 'init=0', 'mode=0', 'start=0', 'stop=0',
                            'cleanup=1 elapsed_ms=10000 location_reports=1 valid=1 first_fix_ms=501 abi_errors=0 outside_session=0',
                            'client_exit=0', 'daemon_exit_gpsd=124', 'daemon_exit_lhd=124', 'STOPPED', idle, 'RESTORED'])
        self.assertEqual(result(sample), 'valid=1 first_fix_ms=501')
        for key in ['mode=0', 'start=0', 'daemon_exit_gpsd=124', 'abi_errors=0',
                    'valid=1', 'location_reports=1', 'RESTORED', 'ISOLATED']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                result(sample.replace(key, ''))
