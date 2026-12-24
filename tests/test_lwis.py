import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import lwis_incremental as lwis


class LwisTest(unittest.TestCase):
    def test_after_boot(self):
        config = (ROOT/'ports/phone/config'/lwis.CONFIG[1:]).read_bytes()
        original = json.loads(config)
        patched = lwis.configure(config)
        data = json.loads(patched)
        job, = [x for x in data['jobs'] if x.get('condition') == 'bootevent.boot.completed=true']
        commands = job['cmds'][-7:]
        self.assertEqual(commands, ['insmod /vendor/modules/'+n for n in lwis.MODULES])
        self.assertEqual(commands[-1], 'insmod /vendor/modules/lwis.ko')
        del job['cmds'][-7:]
        self.assertEqual(original, data)
        with self.assertRaises(ValueError):
            lwis.configure(patched)
        with self.assertRaises(ValueError):
            lwis.configure(config.replace(b'completed=true', b'completed=false'))

    def test_nfc_preserves_camera(self):
        from nfc_incremental import NFC
        camera = lwis.configure((ROOT/'ports/phone/config'/lwis.CONFIG[1:]).read_bytes())
        patched = lwis.configure(camera, [NFC])
        data = json.loads(patched)
        job, = [x for x in data['jobs'] if x.get('condition') == 'bootevent.boot.completed=true']
        self.assertEqual(job['cmds'].pop(), 'insmod /vendor/modules/st21nfc.ko')
        self.assertEqual(data, json.loads(camera))
        with self.assertRaises(ValueError):
            lwis.configure(patched, [NFC])
