import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import phone_profile as profile


class PhoneProfileTest(unittest.TestCase):
    def test_reject_missing_or_ambiguous_override(self):
        for data in ('', 'a=0\na = 1\n', 'a.extra=2\n'):
            with self.assertRaises(ValueError):
                profile.configure(data, {'a': '2'}, {})
        with self.assertRaises(ValueError):
            profile.configure('a = 1\n', {}, {'a': '2'})

    def test_only_declared_changes(self):
        data = 'const.build.characteristics=default\nconst.product.devicetype=default\n'
        out = profile.configure(data, {'const.product.devicetype': 'phone'}, profile.EXTRA)
        self.assertTrue(out.startswith('const.build.characteristics=default\nconst.product.devicetype=phone\n'))
        self.assertNotIn('rotate_policy', out)
        self.assertNotIn('phyrotation', out)
        self.assertIn('const.product.os.dist.apiversion=260000\n', out)
        self.assertIn('const.product.os.dist.apiname=26.0.0\n', out)
        self.assertNotIn('security_patch', out)

    def test_bounded_payload(self):
        manifest = json.loads((profile.ROOT/'baselines/phone-profile.json').read_text())
        paths = {profile.LD, profile.INFO, profile.RT, profile.PARA, profile.FW, profile.CODEC}
        self.assertEqual(set(manifest['input']), paths)
        self.assertEqual(set(manifest['output']), paths)
        self.assertTrue(all(manifest['input'][p] != manifest['output'][p] for p in paths))
        product = json.loads((profile.ROOT/'overlay/vendor/google/panther/config.json').read_text())
        self.assertEqual(product['device_stack_size'], 1024 * 1024)


if __name__ == '__main__':
    unittest.main()
