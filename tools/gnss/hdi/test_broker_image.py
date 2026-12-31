"""Offline checks of image scope, labels, pinned inputs and HDF retention."""
from pathlib import Path
import json
import tempfile
import unittest

if __package__:
    from . import broker_image as b
else:
    import broker_image as b


class BrokerImageTest(unittest.TestCase):
    def setUp(self):
        self.hashes = {name: 'new' for name in b.FILES | {b.LIB}}
        new = b.overlay(self.hashes)
        self.before = {path: ('file', sha, *new[b.LIB][2:]) for path, sha in b.image.PAYLOAD.items()}
        self.after = {**self.before, **new}

    def test_expiry_manifest(self):
        root = Path(__file__).resolve().parents[3]/'out/trio2'
        full = root/'receiver-broker12'
        short = root/'receiver-broker12-8s'
        if not full.exists() or not short.exists():
            self.skipTest('needs private broker12 and test-limit packages')
        hashes, deps = b.expected(full)
        self.assertEqual(hashes[b.SERVICE], b.INTERVAL_SERVICE)
        self.assertEqual(deps[b.SERVICE], b.STOCK_SERVICE)
        self.assertIn(b.CFG, b.managed_overlay(hashes))
        with self.assertRaisesRegex(ValueError, 'unrecognized'):
            b.expected(short)
        a, c = [(json.loads((path/'manifest.json').read_text())) for path in (full, short)]
        self.assertEqual(a['external'], c['external'])
        self.assertEqual(a['needed'], c['needed'])
        self.assertEqual({k for k in a['members'] if a['members'][k] != c['members'][k]}, {'gps-client'})

    def test_limited_broker_upgrade(self):
        root = Path(__file__).resolve().parents[3]/'out/trio2'
        old = root/'receiver-broker11'
        new = root/'receiver-broker12'
        if not old.exists() or not new.exists():
            self.skipTest('needs broker11 and broker12 packages')
        before, dependencies = b.expected(old)
        after, deps = b.expected(new)
        self.assertEqual(dependencies, deps)
        self.assertEqual({k for k in after if before[k] != after[k]}, {b.DIR+'/broker', b.DIR+'/SHA256SUMS'})
        check = Path(__file__).with_name('check-managed.sh').read_text()
        for data in (before, after):
            self.assertIn(data[b.DIR+'/SHA256SUMS'], check)
            self.assertIn(b.CFG, b.managed_overlay(data))

    def test_install_scope(self):
        b.validate_base(self.before, {})
        b.compare(self.before, self.after, self.hashes)
        self.assertEqual(len(self.after) - len(self.before), 6)
        self.assertEqual(b.metadata(b.LIB), (0o644, 'vendor_lib_file'))
        for path in b.FILES | {b.DIR}:
            mode = 0o700 if Path(path).name in ('broker', 'receiver', 'panther_gnss') else 0o600
            self.assertEqual(self.after[path][2:5], (mode, 0, 0))
            self.assertIn('vendor_bin_file', str(self.after[path][-1]))

    def test_managed_listener_only(self):
        key = b.DIR+'/SHA256SUMS'
        with self.assertRaises(ValueError):
            b.managed_overlay({**self.hashes, key: b.PATCHED_MANIFEST})
        hashes = b.managed_overlay({**self.hashes, key: b.SUPERVISED_MANIFEST})
        after = {**self.before, **b.overlay(hashes)}
        b.compare(self.before, after, hashes)
        self.assertEqual(b.metadata(b.CFG), (0o644, 'vendor_etc_file'))
        with self.assertRaises(ValueError):
            b.validate_base({**self.before, b.CFG: after[b.CFG]}, {})
        with self.assertRaises(ValueError):
            b.compare(self.before, after, self.hashes)
        with self.assertRaises(ValueError):
            b.compare(self.before, self.after, hashes)
        cfg = json.loads(b.CFG_SOURCE.read_text())
        service, = cfg['services']
        job, = cfg['jobs']
        self.assertEqual(job['condition'], 'bootevent.boot.completed=true')
        self.assertEqual(job['cmds'], ['start '+service['name']])
        self.assertEqual(service['path'], [b.DIR+'/broker', '--multi'])
        self.assertCountEqual(service['caps'], ['SYS_ADMIN', 'DAC_OVERRIDE', 'BLOCK_SUSPEND'])
        self.assertEqual(service['once'], 1)
        self.assertEqual(service['start-mode'], 'condition')

    def test_unexpected_changes(self):
        path = b.DIR+'/broker'
        hdf = '/vendor/etc/init/hdf_devhost.cfg'
        for target, row in [(path, ('file', 'new', 0o755, 0, 0, self.after[path][5])),
                            (path, ('file', 'new', 0o700, 1022, 0, self.after[path][5])),
                            (path, (*self.after[path][:5], ())),
                            (b.LIB, self.before[b.LIB]),
                            (hdf, ('file', 'modified')),
                            ('/vendor/etc/init/auto_start.cfg', ('file', 'unexpected'))]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                b.compare(self.before, {**self.after, target: row}, self.hashes)
        with self.assertRaises(ValueError):
            b.compare(self.before, {k: v for k, v in self.after.items() if k != hdf}, self.hashes)

    def test_patched_service_scope(self):
        hashes = {**self.hashes, b.SERVICE: b.PATCHED_SERVICE}
        target = b.overlay(hashes)
        original = ('file', b.STOCK_SERVICE, *target[b.SERVICE][2:])
        before = {**self.before, b.SERVICE: original}
        after = {**before, **target}
        b.validate_base(before, {b.SERVICE: b.STOCK_SERVICE})
        b.compare(before, after, hashes)
        self.assertEqual(after[b.SERVICE][2:], after[b.LIB][2:])
        with self.assertRaises(ValueError):
            b.validate_base(before, {b.SERVICE: b.PATCHED_SERVICE})
        with self.assertRaises(ValueError):
            b.compare(before, {**after, b.SERVICE: original}, hashes)
        with self.assertRaises(ValueError):
            b.compare(before, after, self.hashes)

    def test_bad_source_or_manifest(self):
        with self.assertRaises(ValueError):
            b.validate_base(self.before, {'/vendor/panther/linker64': 'missing'})
        with self.assertRaises(ValueError):
            b.validate_base({**self.before, b.DIR: ('dir', None)}, {})
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp)/b.DIR[1:]/'SHA256SUMS'
            manifest.parent.mkdir(parents=True)
            manifest.write_text('wrong')
            with self.assertRaises(ValueError):
                b.expected(Path(tmp))


if __name__ == '__main__':
    unittest.main()
