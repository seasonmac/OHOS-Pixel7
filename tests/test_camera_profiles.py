import unittest

from tools.camera.profiles import TREE, check, fields, inspect


def wrap(tag, body):
    return bytes([tag * 8 + 2, len(body)]) + body


def tree(raw):
    return wrap(1, raw) + wrap(2, wrap(1, TREE) + wrap(2, b'x'))


def fixture():
    files = {}
    groups = []
    for stem, ident, mode, stream, suffix in [
        ('rear_nagual_normal', 26, 6, 19, '720p_30fps_video_viewfinder_3p'),
        ('rear_sandworm_wide', 27, 3, 8, '1080p_30fps_video_viewfinder'),
        ('front_dokkaebi_normal', 28, 3, 12, '1080p_30fps_video_liveshot'),
    ]:
        base = bytes([8, ident])
        key = base + bytes([16, mode, 24, stream])
        files[stem] = tree(base)
        files[stem + '_full_16_9_' + suffix] = tree(key)
        groups.append(wrap(1, wrap(1, key) + wrap(2, base + bytes([16, 3, 24, 8]))))
    files['fallback_map'] = b''.join(groups)
    boot = '01234567-1234-1234-1234-123456789abc'
    sample = ['sensor-nagual', 'word=0x08e1', 'sensor-dokkaebi', 'word=0x30a1',
              'sensor-sandworm', 'word=0x0386', 'rc=0']
    return files, '\n'.join(['/tmp/identity', boot, '965'] + sample * 3 + ['965', boot])


class CameraProfilesTest(unittest.TestCase):
    def test_mapping(self):
        data, log = fixture()
        rows = inspect(data.__getitem__)
        self.assertEqual([r['profile'] for r in rows], [[26, 6, 19], [28, 3, 12], [27, 3, 8]])
        check(rows, log)
        for old in ('0x0386', 'rc=0', '965', 'sensor-dokkaebi', '01234567'):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(rows, log.replace(old, 'wrong', 1))
        rows[0]['target'][0] = 27
        with self.assertRaises(ValueError):
            check(rows, log)

    def test_wrong_tree_or_link(self):
        for name, old, new in [('rear_nagual_normal', TREE, b'x'*len(TREE)),
                               ('front_dokkaebi_normal', b'\x08\x1c', b'\x08\x1a'),
                               ('fallback_map', b'\x18\x08', b'\x18\x09')]:
            data, _ = fixture()
            data[name] = data[name].replace(old, new, 1)
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect(data.__getitem__)

    def test_wire(self):
        self.assertEqual(list(fields(b'\x0a\x80\x01' + bytes(128))), [(1, bytes(128))])
        for bad in (b'\x08', b'\x0a\x80', b'\x0a\x03x', b'\x0a' + b'\xff'*5):
            with self.assertRaises(ValueError):
                list(fields(bad))
