from pathlib import Path
import re
from hashlib import sha256
import json
import os
import tempfile
import unittest

if __package__:
    from .check import inspect
    from . import configure
else:
    from check import inspect
    import configure

ROOT = Path(__file__).parent
MISSING = """manager=1 list_rc=0 listed=0 descriptor_rc=0 described=0
remote_exit=11"""
FOUND = """manager=1 list_rc=0 listed=1 descriptor_rc=0 described=1
instance=remote version_rc=0 major=2 minor=0
remote_exit=0"""
LOCAL = """
instance=local version_rc=0 major=2 minor=0
adapter_table=96 local_config_rc=0
local_exit=0
HDI_PROBE_DONE
"""


class HdiProbe(unittest.TestCase):
    def test_hcb_roundtrip(self):
        hc = Path(os.getenv('HC_GEN', 'out/trio2/gnss-hdi/hc-gen'))
        image = Path(os.getenv('GNSS_VENDOR_IMG', 'out/cp2a/fth-pps01/vendor.img'))
        if not hc.is_file() or not image.is_file():
            self.skipTest('requires local hc-gen and fth-pps01 vendor.img')
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            configure.generate(hc, image, dest)
            cfg = (dest/'hdf_devhost.cfg').read_bytes()
            self.assertEqual(json.loads(cfg)['services'][-1], configure.HOST)
            self.assertEqual(sha256(cfg).hexdigest(),
                             '64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814')
            hcb = (dest/'hdf_default.hcb').read_bytes()
            self.assertEqual(sha256(hcb).hexdigest(),
                             '0ea4c5c955f364edfd28bf7c5ae622cbdb81fbd50a902ffb4d8214f74f6c2a99')
            self.assertEqual(hcb.count(b'gnss_interface_service\0'), 1)
            with self.assertRaises(ValueError):
                configure.check_extension(hcb, hcb)

    def test_remote_config_requires_one_success(self):
        configured = FOUND.replace('remote_exit=', 'remote_config_rc=0\nremote_exit=')
        self.assertTrue(inspect(configured + LOCAL, True))
        for bad in (FOUND, configured.replace('config_rc=0', 'config_rc=-1'),
                    configured.replace('remote_exit=', 'remote_config_rc=0\nremote_exit=')):
            with self.assertRaises(ValueError):
                inspect(bad + LOCAL, True)

    def test_remote_and_local_are_independent(self):
        self.assertFalse(inspect(MISSING + LOCAL))
        self.assertTrue(inspect(FOUND + LOCAL))
        for bad in (MISSING.replace('listed=0', 'listed=1'), MISSING.replace('list_rc=0', 'list_rc=-1'),
                    FOUND.replace('instance=remote', 'instance=local'), FOUND.replace('major=2', 'major=1'),
                    FOUND.replace('remote_exit=0', 'remote_exit=124'), 'remote_exit=10', FOUND + '\n' + FOUND):
            with self.assertRaises(ValueError):
                inspect(bad + LOCAL)

    def test_private_adapter_required(self):
        for bad in ('adapter_table=96', 'local_config_rc=0', 'local_exit=0', 'HDI_PROBE_DONE', 'minor=0'):
            with self.assertRaises(ValueError):
                inspect(FOUND + LOCAL.replace(bad, ''))

    def test_remote_configuration_is_opt_in(self):
        src = (ROOT/'probe.cpp').read_text()
        remote, local = src.split('static int local(bool live = false, bool serve = false, bool candidateService = false)')
        default = re.sub(r'#ifdef SESSION_TEST.*?#endif', '', local, flags=re.S)
        self.assertIn('return local();', default)
        self.assertNotRegex(default, r'runClient\(|session\(|local\(true|system-(session|interval|default)')
        self.assertEqual(re.findall(r'api->(\w+)\(', remote), ['IsProxy', 'GetDesc', 'GetVersion', 'SetGnssConfigPara'])
        self.assertLess(remote.index('if (!configure) return 0'), remote.index('api->SetGnssConfigPara'))
        self.assertIn('!strcmp(argv[1], "remote")) return remote(false)', local)
        self.assertIn('!strcmp(argv[1], "remote-config")) return remote(true)', local)
        self.assertEqual(re.findall(r'api->(\w+)\(', local), ['SetGnssConfigPara'])
        self.assertLess(local.index('resolve(self) != expected'), local.index('api->SetGnssConfigPara'))
        self.assertNotRegex(src, r'(EnableGnss|StartGnss|GetCachedGnss|SetGnssReferenceInfo|RegisterServiceStatus)')
        self.assertNotRegex((ROOT/'run.sh').read_text(), r'(gps-client|gpsd|/dev/ttyBCM|/sys/devices/|mount )')


if __name__ == '__main__':
    unittest.main()
