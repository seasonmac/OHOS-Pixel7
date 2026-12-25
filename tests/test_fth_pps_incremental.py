import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import fth_pps_incremental as image


class FthPpsImage(unittest.TestCase):
    def setUp(self):
        config = (ROOT/'ports/phone/config'/image.CONFIG[1:]).read_bytes()
        self.base = image.configure(config, image.EXISTING)

    def test_after_boot_with_provider_first(self):
        result = json.loads(image.startup(self.base))
        job, = [j for j in result['jobs'] if j.get('condition') == 'bootevent.boot.completed=true']
        self.assertEqual(job['cmds'][-3:], [
            'insmod /vendor/modules/goog_touch_interface.ko',
            'insmod /vendor/modules/fps_touch_handler.ko',
            'insmod /vendor/modules/bbd_pps_gpio.ko',
        ])
        del job['cmds'][-3:]
        self.assertEqual(result, json.loads(self.base))

    def test_wrong_boot_order_or_duplicate_rejected(self):
        for config in (self.base.replace(b'completed=true', b'completed=false'),
                       self.base.replace(b'bcm47765.ko', b'missing.ko'),
                       image.startup(self.base)):
            with self.assertRaises(ValueError):
                image.startup(config)

    def test_mismatched_pps_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root/image.PPS
            bad.write_bytes(b'unpinned')
            with self.assertRaisesRegex(ValueError, 'unexpected PPS'):
                image.build(root, root, root, root, bad, root/'dest')
            self.assertFalse((root/'dest').exists())
