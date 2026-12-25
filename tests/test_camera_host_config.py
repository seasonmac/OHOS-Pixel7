"""Verify the additional panther camera host preserves existing HDF registrations."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.camera.host.build import generate, HOST
from tools.camera.bridge.check import check as check_sessions
from tools.gnss.hdi.configure import check_extension


class CameraHost(unittest.TestCase):
    def test_dual_session_evidence(self):
        path = Path(os.getenv('CAMERA_BRIDGE_LOG', 'out/trio2/session01.log'))
        if not path.is_file():
            self.skipTest('needs dual-camera session capture')
        log = path.read_text()
        check_sessions(log)
        for evidence in ('hwl session released id=0', 'hwl session id=1 rc=0 valid=1',
                         'bridge worker_reaped=1', 'duplicate=-1', 'again=-5'):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                check_sessions(log.replace(evidence, 'missing', 1))
        with self.assertRaises(ValueError):
            check_sessions(log + '\nhwl request id=0 rc=0 accepted=1\n')

    def test_session_and_channel(self):
        with TemporaryDirectory() as tmp:
            sources = ['vdi/test_session.cpp']
            # Darwin lacks AF_UNIX SOCK_SEQPACKET. Run the transport test
            # against OHOS itself using tools/camera/bridge/test-device.sh.
            if sys.platform.startswith('linux'):
                sources.append('bridge/test_channel.cpp')
            for source in sources:
                with self.subTest(source=source):
                    exe = Path(tmp)/'client'
                    subprocess.run([os.getenv('CXX', 'c++'), '-std=c++17', '-pthread', '-Wall', '-Wextra',
                                    '-Werror', 'tools/camera/' + source, '-o', exe],
                                   check=True, timeout=60)
                    subprocess.run([exe], check=True, timeout=10)

    def test_callback_lifetime(self):
        with TemporaryDirectory() as tmp:
            exe = Path(tmp)/'callback'
            subprocess.run([os.getenv('CXX', 'c++'), '-std=c++17', '-pthread', '-Wall', '-Wextra',
                            '-Werror', 'tools/camera/vdi/test_callback.cpp', '-o', exe],
                           check=True, timeout=60)
            subprocess.run([exe], check=True, timeout=10)

    def test_device_config(self):
        self.assertEqual(HOST['path'], ['/vendor/bin/hdf_devhost', '-i', '11', '-n', 'camera_host'])
        self.assertEqual(HOST['uid'], 'camera_host')
        with self.assertRaises(ValueError):
            check_extension(bytes(64), bytes(64) + b'\x01location\0', 'camera')

    def test_real_vendor(self):
        hc = Path(os.getenv('HC_GEN', 'out/trio2/gnss-hdi/hc-gen'))
        image = Path(os.getenv('CAMERA_VENDOR_IMG', 'out/trio2/gnss01/vendor.img'))
        if not hc.is_file() or not image.is_file():
            self.skipTest('needs gnss01 vendor.img and hc-gen')
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'candidate'
            generate(hc, image, dest)
            cfg = json.loads((dest/'hdf_devhost.cfg').read_text())
            self.assertEqual(len(cfg['services']), 12)
            self.assertEqual(cfg['services'][-1], HOST)
            self.assertEqual(cfg['services'][-2]['name'], 'location_host')
            hcb = (dest/'hdf_default.hcb').read_bytes()
            for name in (b'camera_service', b'gnss_interface_service', b'libcamera_host_service_1.0.z.so'):
                self.assertEqual(hcb.count(name + b'\0'), 1)
            camera = (dest/'camera_host_config.hcb').read_bytes()
            self.assertEqual(camera.count(b'libpanther_camera_vdi.z.so\0'), 1)
            self.assertEqual(camera.count(b'.so\0'), 1)
            with self.assertRaises(FileExistsError):
                generate(hc, image, dest)
