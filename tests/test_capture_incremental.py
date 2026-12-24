import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import capture_incremental as mic


class CaptureConfigTest(unittest.TestCase):
    def test_preserves_speaker(self):
        data = (ROOT/'ports/phone/config'/mic.POLICY[1:]).read_bytes()
        old = ET.fromstring(data)
        changed = mic.policy(data)
        root = ET.fromstring(changed)
        for tag, name in [('pipe','primary_output'), ('device','Speaker_Out')]:
            selector = f".//{tag}[@name='{name}']"
            self.assertEqual(ET.tostring(root.find(selector)), ET.tostring(old.find(selector)))
        src = root.find(".//pipe[@role='input']")
        dev = root.find(".//device[@role='input']")
        self.assertEqual(dev.get('supportPipes'), src.get('name'))
        stream = src.find('streamProps/streamProp')
        self.assertEqual(stream.get('supportDevices'), dev.get('name'))
        self.assertEqual(int(stream.get('bufferSize')), 48000*2*2//50)
        with self.assertRaises(ValueError):
            mic.policy(changed)

    def test_add_one_input(self):
        data = (ROOT/'ports/phone/config'/mic.PORTS[1:]).read_bytes()
        changed = mic.ports(data)
        adapter, = json.loads(changed)['adapters']
        self.assertEqual(adapter['portnum'], 2)
        self.assertEqual(adapter['port'][0], json.loads(data)['adapters'][0]['port'][0])
        self.assertEqual(adapter['port'][1], dict(dir='PORT_IN', id=0, name='AIP'))
        with self.assertRaises(ValueError):
            mic.ports(changed)

    def test_permissions(self):
        old = b'/dev/snd/pcmC0D5p 0660 root audio_host\n/dev/code_sign 0660 0 3060\n'
        changed = mic.permission(old)
        self.assertEqual(changed, old + b'/dev/snd/pcmC0D8c 0660 root audio_host\n')
        with self.assertRaises(ValueError):
            mic.permission(changed)
