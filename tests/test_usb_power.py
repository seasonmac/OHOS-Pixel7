import unittest
from tools.power.check_usb import sample


FULL = """POWER_SUPPLY_STATUS=Full
POWER_SUPPLY_CURRENT_NOW=-1000
POWER_SUPPLY_CHARGE_COUNTER=4156000
POWER_SUPPLY_CAPACITY=100
POWER_SUPPLY_TEMP=258
POWER_SUPPLY_PRESENT=1
POWER_SUPPLY_VOLTAGE_NOW=4379218
USB_ONLINE=1
chargingStatus: 3
pluggedType: 2
capacity: 100
temperature: 258
present: 1
voltage: 4379218
"""


class UsbPowerTest(unittest.TestCase):
    def test_full_is_not_charging(self):
        self.assertEqual(sample(FULL)['mismatches'], [])
        changed = FULL.replace('Full', 'Charging')
        self.assertEqual(sample(changed)['mismatches'], ['charging state'])
        self.assertFalse(sample(changed.replace('chargingStatus: 3', 'chargingStatus: 1'))['mismatches'])

    def test_mismatch_and_missing_sample(self):
        bad = FULL.replace('USB_ONLINE=1', 'USB_ONLINE=0').replace('voltage: 4379218', 'voltage: 4379')
        self.assertEqual(sample(bad)['mismatches'], ['USB source', 'voltage'])
        with self.assertRaises(KeyError):
            sample('BatteryService unavailable')
