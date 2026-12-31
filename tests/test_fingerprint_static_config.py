from pathlib import Path
import unittest

from tools.fingerprint.static_config import observed_type, static_config


class SensorConfig(unittest.TestCase):
    def test_display_selector_is_mandatory_and_unique(self):
        self.assertEqual(observed_type('hal_display_type=7\nhal_released=1\n'), 7)
        for log in ('', 'hal_display_type=-1', 'hal_display_type=7x',
                    'hal_display_type=7\nhal_display_type=7\n'):
            with self.assertRaises(ValueError):
                observed_type(log)

    def test_reject_other_hal(self):
        with self.assertRaisesRegex(ValueError, 'wrong CP3A'):
            static_config(b'', 7)

    def test_cp3a_panther_configuration(self):
        hal = Path(__file__).resolve().parents[1]/'out/trio2/cp3a-fp/private/libgf_hal.so'
        if not hal.is_file():
            self.skipTest('local CP3A factory extraction unavailable')
        data = hal.read_bytes()
        self.assertEqual(static_config(data, 7), (540, 1713, 100))
        for selector in (0, 6, 8, 16):
            with self.assertRaisesRegex(ValueError, 'did not select'):
                static_config(data, selector)
