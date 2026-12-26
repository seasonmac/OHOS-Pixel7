"""Exercise read-only startup checks on a private fake proc tree."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = (HERE/'check-managed.sh').read_text()
IMAGE = HERE.parents[2]/'out/trio2/gnss-broker-super11'


class ManagedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for pid in ('1', '2', '3'):
            (self.root/pid/'ns').mkdir(parents=True)
            (self.root/pid/'root').symlink_to(self.root)
            if pid == '1':
                (self.root/pid/'ns/net').touch()
            else:
                os.link(self.root/'1/ns/net', self.root/pid/'ns/net')
        (self.root/'2/fd').mkdir()
        (self.root/'2/fd/4').symlink_to('socket:[123]')
        (self.root/'2/net').mkdir()
        (self.root/'2/net/unix').write_text('abcd: 1 0 00010000 0005 01 123 @panther.gnss.receiver.v1\n')
        (self.root/'2/status').write_text('Uid:\t0 0 0 0\nCapEff:\t0000001000200002\n')
        (self.root/'2/exe').symlink_to('/vendor/bin/panther_gnss/broker')
        (self.root/'3/status').write_text('Uid:\t1022 1022 1022 1022\n')
        (self.root/'3/comm').write_text('location_host\n')
        for f in ('vendor/bin/panther_gnss/broker', 'bin/sh', 'vendor/panther/linker64',
                  'data/local/tmp', 'data/vendor', 'vendor/lib64/vendorGnssAdapter.so',
                  'vendor/lib64/libgnss_interface_service_2.0.z.so'):
            (self.root/f).parent.mkdir(exist_ok=True, parents=True)
            (self.root/f).touch()

    def check(self, error=None):
        functions = SCRIPT[SCRIPT.index('fail()'):SCRIPT.index('# No target directory')]
        functions = functions.replace('-ef "$item"', '-ef "$proc$item"')
        script = 'set -eu; proc=$1; broker=2; host=3; pkg=/vendor/bin/panther_gnss\n' + functions
        result = subprocess.run(['sh', '-c', script+'check_processes; check_listener', 'sh', self.root],
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, int(error is not None), result.stdout+result.stderr)
        if error:
            self.assertIn('managed_error='+error, result.stdout)

    def test_admission(self):
        subprocess.run(['sh', '-n', HERE/'check-managed.sh'], check=True)
        self.check()
        (self.root/'2/fd/4').unlink()
        self.check('listener_owner')
        (self.root/'2/net/unix').write_text('a: 1 0 00000000 0005 03 123 @panther.gnss.receiver.v1\n')
        self.check('listener')

    def test_private_namespace(self):
        (self.root/'2/ns/net').unlink()
        (self.root/'2/ns/net').touch()
        self.check('host_netns')

    def test_permissions(self):
        (self.root/'2/status').write_text('Uid: 0 0 0 0\nCapEff: 0000000000200000\n')
        self.check('caps')

    def test_image(self):
        if not (IMAGE/'vendor.img').is_file():
            self.skipTest('requires broker11 images')
        def read(path):
            debugfs = os.getenv('DEBUGFS') or shutil.which('debugfs') or '/usr/local/opt/e2fsprogs/sbin/debugfs'
            part = 'system' if path.startswith('/system/') else 'vendor'
            name = path if part == 'system' else path.removeprefix('/vendor')
            return subprocess.run([debugfs, '-R', 'cat '+name, IMAGE/(part+'.img')],
                                  check=True, capture_output=True).stdout
        init = read('/system/bin/init')
        cfg = json.loads(read('/vendor/etc/init/panther_gnss.cfg'))
        self.assertEqual(cfg, json.loads((HERE/'panther_gnss.cfg').read_text()))
        for cap in cfg['services'][0]['caps']:
            self.assertIn(cap.encode()+b'\0', init)
        users = read('/system/etc/passwd').decode().splitlines()
        self.assertTrue(any(x.startswith('location_host:x:1022:1022:') for x in users))
        sandbox = json.loads(read('/system/etc/sandbox/chipset-sandbox.json'))
        for path in ('/data', '/dev', '/sys', '/proc', '/vendor', '/system/bin', '/system/lib64'):
            self.assertTrue(any(row['src-path'] == row['sandbox-path'] == path and
                                'bind' in row['sandbox-flags'] for row in sandbox['mount-bind-paths']))
        self.assertIn({'target-name': '/system/bin', 'link-name': '/bin'}, sandbox['symbol-links'])
        board = json.loads(read('/vendor/etc/init/panther.cfg'))
        boot = [c for job in board['jobs'] if job.get('condition') == cfg['jobs'][0]['condition']
                for c in job['cmds']]
        for mod in ('bcm47765', 'bbd_pps_gpio'):
            self.assertIn(f'insmod /vendor/modules/{mod}.ko', boot)


if __name__ == '__main__':
    unittest.main()
