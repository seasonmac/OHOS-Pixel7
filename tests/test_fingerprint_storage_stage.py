from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.fingerprint import storage_stage as stage


class StorageTransfer(unittest.TestCase):
    def setUp(self):
        self.files = {'private/g7.app': b'test'}
        report = dict(factory_sha256=stage.FACTORY, bootloader=stage.LOADER, trusty=stage.TEE,
                      g7_sha256=sha256(b'test').hexdigest(), elf={})
        for name in (*stage.START, 'linker64', 'libtrusty.so', 'libc.so', 'unused.so'):
            data = b'\x7fELF\x02\x01'+bytes(12)+b'\xb7\x00'+name.encode()
            report['elf'][name] = dict(sha256=sha256(data).hexdigest(), group='storage',
                                       needed=['libtrusty.so', 'libc.so'] if name in stage.START else [])
            self.files['private/'+name] = data
        self.files['report.json'] = json.dumps(report).encode()

    def test_only_exact_dependency_closure_and_explicit_ta(self):
        expected = {'linker64', 'libc.so', 'libtrusty.so', *stage.START}
        for mode in ('deps', 'storage'):
            self.assertEqual(set(stage.select(self.files, mode)), expected)
        self.assertEqual(set(stage.select(self.files, 'app')), expected | {'g7.app'})

    def test_bad_elf_ta_or_target_rejected(self):
        for name in ('private/g7.app', 'private/storageproxyd', 'private/libc.so'):
            with self.assertRaises(ValueError):
                stage.select({**self.files, name: b'bad'}, 'app')
        self.files['report.json'] = self.files['report.json'].replace(b'15729144', b'15179829')
        with self.assertRaisesRegex(ValueError, 'version'):
            stage.select(self.files, 'storage')

    def test_goodix_has_no_proxy_or_ta(self):
        report = json.loads(self.files['report.json'])
        spec = report['elf'][stage.START[0]].copy()
        spec['group'] = 'goodix'
        report['elf'][stage.GOODIX] = spec
        self.files['private/'+stage.GOODIX] = self.files['private/'+stage.START[0]]
        self.files['report.json'] = json.dumps(report).encode()
        self.assertEqual(set(stage.select(self.files, 'goodix')),
                         {stage.GOODIX, 'libtrusty.so', 'libc.so', 'linker64'})

    def test_version_and_init_have_vendor_hal_without_ta_or_auth_service(self):
        report = json.loads(self.files['report.json'])
        spec = report['elf'][stage.START[0]].copy()
        spec['group'] = 'goodix'
        report['elf']['libgf_hal.so'] = spec
        self.files['private/libgf_hal.so'] = self.files['private/'+stage.START[0]]
        self.files['report.json'] = json.dumps(report).encode()
        for mode in ('version', 'init'):
            self.assertEqual(set(stage.select(self.files, mode)),
                             {*stage.START, 'libgf_hal.so', 'libtrusty.so', 'libc.so', 'linker64'})

    def test_manifest_replacement_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'cp3a-fp').mkdir()
            (root/'cp3a-fp/SHA256SUMS').write_bytes(b'')
            with self.assertRaisesRegex(ValueError, 'manifest hash'):
                stage.verify(root)

    def test_no_implicit_execution(self):
        script = Path(__file__).resolve().parents[1]/'tools/fingerprint/storage-live.sh'
        for args in ([], ['serial', 'missing'], ['serial', 'missing', 'other']):
            result = subprocess.run(['bash', script, *args], text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('usage:', result.stderr)
        for block in script.read_text().split("<<'DEVICE'\n")[1:]:
            subprocess.run(['sh', '-n'], input=block.split('\nDEVICE\n')[0], text=True, check=True)
