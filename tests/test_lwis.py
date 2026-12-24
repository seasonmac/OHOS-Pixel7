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

    def test_combined_after_camera(self):
        from nfc_incremental import COMBINED
        from peripheral_check import MODULES
        self.assertEqual(set(COMBINED), set(MODULES))
        camera = lwis.configure((ROOT/'ports/phone/config'/lwis.CONFIG[1:]).read_bytes())
        patched = lwis.configure(camera, COMBINED)
        data = json.loads(patched)
        job, = [x for x in data['jobs'] if x.get('condition') == 'bootevent.boot.completed=true']
        self.assertEqual(job['cmds'][-3:], ['insmod /vendor/modules/'+n for n in
                                           ('goodixfp.ko', 'bcm47765.ko', 'st21nfc.ko')])
        del job['cmds'][-3:]
        self.assertEqual(data, json.loads(camera))
        with self.assertRaises(ValueError):
            lwis.configure(patched, COMBINED)

    def test_peripheral_boot_verification(self):
        from tools.peripherals.verify import verify
        from peripheral_check import MODULES
        entries = {'/vendor/modules/'+name: {'sha256': digest} for name, digest in MODULES.items()}
        entries['/vendor/etc/init/panther.cfg'] = {'sha256': 'a'*64}
        manifest = {'entries': entries}
        body = ''.join(data['sha256']+'  '+path+'\n' for path, data in entries.items()) + 'live\n'*3 + 'BOUND\n'
        a, b = [c*36+'\n'+body for c in 'ab']
        self.assertEqual(len(verify(manifest, [a,b])), 2)
        for bad in [a, b.replace('live\n', '', 1), b.replace('a'*64, 'b'*64), b.replace('BOUND', '')]:
            with self.assertRaises(ValueError):
                verify(manifest, [a,bad])
