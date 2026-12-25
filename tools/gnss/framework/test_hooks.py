import io
from hashlib import sha256
from pathlib import Path
import unittest

if __package__:
    from . import audit_hooks as hooks
else:
    import audit_hooks as hooks


class HookTests(unittest.TestCase):
    def test_boundaries(self):
        raw = b'x'.join(hooks.TAGS) * 2
        for chunk in (1, 13, 32, 64, 128, 512):
            digest, counts = hooks.scan(io.BytesIO(raw), chunk)
            self.assertEqual(digest, sha256(raw).hexdigest())
            self.assertEqual(counts, dict.fromkeys(hooks.TAGS, 2))

    def test_unreviewed_inputs(self):
        for name in hooks.IMAGES:
            counts = dict.fromkeys(hooks.TAGS, 0)
            if name == 'system.img':
                counts.update(zip(hooks.TAGS, (1, 1, 1, 5, 18)))
            with self.assertRaisesRegex(ValueError, 'image changed'):
                hooks.check(name, 'changed', counts)
            for tag in hooks.TAGS:
                changed = counts.copy()
                changed[tag] += 1
                with self.assertRaisesRegex(ValueError, 'symbol counts'):
                    hooks.check(name, hooks.IMAGES[name], changed)

    def test_reviewed_images(self):
        root = Path(__file__).resolve().parents[3]/'out/trio2/gnss01'
        if not all((root/name).exists() for name in hooks.IMAGES):
            self.skipTest('requires the local gnss01 images')
        hooks.audit(root)


if __name__ == '__main__':
    unittest.main()
