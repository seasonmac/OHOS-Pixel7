import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from phone162 import SHA, avb, bind_developer_mode, developer_cmdline


def config(value):
    return json.dumps(dict(jobs=[dict(name='boot', cmds=[
        'setparam const.security.developermode.state ' + value])]))


def fixture():
    size = 8192
    boot = bytearray(131072)
    boot[:8] = b'ANDROID!'
    struct.pack_into('<I', boot, 40, 4)
    boot[44:1580] = b'hardware=panther'.ljust(1536, b'\0')
    boot[4096:size] = b'k' * 4096
    boot[-64:-60] = b'AVBf'
    struct.pack_into('>QQQ', boot, len(boot)-52, size, size, 512)
    boot[size:size+4] = b'AVB0'
    struct.pack_into('>Q', boot, size+104, 200)
    d = size + 256
    struct.pack_into('>QQQ', boot, d, 2, 184, size)
    boot[d+24:d+31] = b'sha256\0'
    struct.pack_into('>III', boot, d+56, 4, 32, 32)
    boot[d+132:d+136] = b'boot'
    boot[d+168:d+200] = SHA(bytes(32)+boot[:size]).digest()
    vbmeta = bytearray(4096)
    vbmeta[:4] = b'AVB0'
    struct.pack_into('>QQ', vbmeta, 96, 0, 408)
    vbmeta[256:456] = boot[d:d+200]
    return boot, vbmeta


class DeveloperBootTest(unittest.TestCase):
    def test_sync_both_states_and_preserve_payload(self):
        boot, vbmeta = fixture()
        for setting, expected in [('true', True), ('false', False)]:
            new, paired, state = bind_developer_mode(boot, vbmeta, config(setting))
            self.assertEqual(state, expected)
            self.assertTrue(new[44:1580].rstrip(b'\0').endswith(
                f' buildvariant=user developer_mode={int(expected)}'.encode()))
            size, desc = avb(new, 'boot')
            self.assertEqual(new[1580:size], boot[1580:size])
            self.assertEqual(paired[256:456], desc)
            self.assertEqual(paired[456:], vbmeta[456:])
            self.assertNotIn(b'developer_mode', boot)

    def test_mismatches_rejected(self):
        boot, vbmeta = fixture()
        vbmeta[430] ^= 1
        with self.assertRaises(ValueError):
            bind_developer_mode(boot, vbmeta, config('true'))
        boot[5000] ^= 1
        with self.assertRaisesRegex(ValueError, 'digest'):
            bind_developer_mode(boot, vbmeta, config('true'))

    def test_ambiguous_or_invalid_input(self):
        for suffix in (b'buildvariant=eng', b'foo.developer_mode=0', b'--', b'x'*1510):
            header = (b'hardware=panther ' + suffix).ljust(1536, b'\0')
            with self.assertRaises(ValueError):
                developer_cmdline(header, config('true'))
        for cfg in (config('1'), config('true').replace('boot', 'init'), '{"jobs":[]}'):
            with self.assertRaises(ValueError):
                developer_cmdline(b'hardware=panther'.ljust(1536, b'\0'), cfg)
