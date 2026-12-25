"""Offline registration checks against local Panther images, without starting HDF."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.fingerprint.hdi import configure as fp

ROOT = Path(__file__).resolve().parents[1]
TRIO = ROOT/'out/trio2'
SYSTEM = TRIO/'gnss01/system.img'
VENDOR = TRIO/'gnss01/vendor.img'
CAMERA = TRIO/'camera-config01'
HC = TRIO/'gnss-hdi/hc-gen'
SDK = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
DEBUGFS = Path(os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'))


class Candidate(unittest.TestCase):
    def setUp(self):
        for path in (SYSTEM, VENDOR, HC, DEBUGFS, SDK/'llvm/bin/llvm-readelf'):
            if not path.is_file():
                self.skipTest('requires local input '+path.name)
        wd = tempfile.TemporaryDirectory()
        self.addCleanup(wd.cleanup)
        self.tmp = Path(wd.name)
        self.dest = self.tmp/'out'

    def generate(self, camera=None):
        return fp.generate(SYSTEM, VENDOR, HC, self.dest, SDK, DEBUGFS, camera)

    def test_preexisting_useriam_and_gnss_hosts_unchanged(self):
        report = self.generate()
        original = json.loads(subprocess.check_output(
            [DEBUGFS, '-R', 'cat /etc/init/hdf_devhost.cfg', VENDOR], stderr=subprocess.DEVNULL))
        result = json.loads((self.dest/fp.CFG).read_bytes())
        self.assertEqual(result['services'].pop(), report['host'])
        self.assertEqual(original, result)
        self.assertEqual(report['host']['path'], ['/vendor/bin/hdf_devhost', '-i', '11', '-n', fp.HOST])
        self.assertEqual((report['uid'], report['gid'], report['sa_id']), (1115, 1115, 943))
        self.assertFalse(report['deployable'])
        self.assertEqual(report['output_sha256'][fp.HCB],
                         'efd3efe0e498b0137d2b52ac86811eb31f910cab462bf020ea828b57a35dd32f')
        self.assertEqual(report['output_sha256'][fp.CFG],
                         'c9687aefccc828a7eb433a6538d82436d4dfc7d329336438e131abf366d608b4')
        self.assertIn((fp.HERE/'host.hcs').read_text(), (self.dest/'hdf_default.d.hcs').read_text())
        with self.assertRaises(FileExistsError):
            self.generate()

    def test_camera_keeps_index_and_new_host_follows(self):
        if not (CAMERA/fp.HCB).is_file():
            self.skipTest('requires local camera candidate')
        report = self.generate(CAMERA)
        result = json.loads((self.dest/fp.CFG).read_bytes())
        self.assertEqual(report['host']['path'][2], '12')
        self.assertEqual(result['services'][-2]['name'], 'camera_host')
        self.assertEqual(result['services'][:-1], json.loads((CAMERA/fp.CFG).read_bytes())['services'])
        self.assertEqual(report['output_sha256'][fp.HCB],
                         '57133a6f8263dad9d780660ad3dfc4a47d0e1fad0db2682ee2fb17d0eb6b6d87')

    def test_unverified_host_pair_rejected_before_writing(self):
        for name in (fp.CFG, fp.HCB):
            (self.tmp/name).write_bytes(b'')
        with self.assertRaisesRegex(ValueError, 'camera host configuration'):
            self.generate(self.tmp)
        self.assertFalse(self.dest.exists())
