import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from haptic_incremental import extend, host


class HapticConfig(unittest.TestCase):
    def test_host_is_appended_once(self):
        services = [dict(name=f'host{i}', path=['binary', '-i', str(i)]) for i in range(9)]
        changed = host(json.dumps(dict(services=services)))
        result = json.loads(changed)['services']
        self.assertEqual(result[:-1], services)
        self.assertEqual(result[-1]['path'][2], '9')
        self.assertEqual(result[-1]['gid'], ['vibrator_host', 'input'])
        with self.assertRaises(ValueError):
            host(changed)
        with self.assertRaises(ValueError):
            host(json.dumps(dict(services=services[::-1])))

    def test_only_container_lengths_may_change(self):
        def table(data):
            raw = bytearray(120) + data
            for offset in (16, 26, 56):
                struct.pack_into('<I', raw, offset, len(raw)-offset-4)
            return bytes(raw)
        original = table(b'')
        new = table(b'\x01vibrator\0')
        self.assertEqual(extend(original, new), new)
        for invalid in (original, table(b'\x01power\0'), new[:78]+b'!'+new[79:]):
            with self.assertRaises(ValueError):
                extend(original, invalid)
