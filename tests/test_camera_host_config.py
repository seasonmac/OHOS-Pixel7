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

        with self.assertRaises(ValueError):
            check_sessions(log, stream=True)

    def test_configuration_log_contract(self):
        # Synthetic parser fixture only. It is never a device result.
        rows = []
        for i in (0, 1):
            rows.extend([f'hwl session begin id={i}', f'hwl session id={i} rc=0 valid=1',
                         f'bridge open={i} rc=0 valid=1',
                         f'hwl configure begin id={i} stream=0 format=35 size=640x480',
                         f'hwl configure id={i} rc=0 single=1',
                         f'hwl configured id={i} stream=0 format=35 max=8 producer=131072 consumer=0',
                         f'bridge configured={i} stream=1 size=640x480 max=8 released=1',
                         f'hwl session released id={i}', f'hwl device released id={i} result=0',
                         f'bridge close={i} rc=0 duplicate=-1 again=-5'])
        rows.extend(['bridge worker_reaped=1', 'callbacks=replaced released=2 unsolicited=0',
                     'VDI_OK version=1 cameras=2 closed=1'])
        text = '\n'.join(rows)
        check_sessions(text, stream=True)
        for corrupt in ('max=8 released=1', 'bridge configured=0', 'format=35', 'rc=0 single=1'):
            with self.subTest(field=corrupt), self.assertRaises(ValueError):
                check_sessions(text.replace(corrupt, 'invalid', 1), stream=True)
        with self.assertRaises(ValueError):
            check_sessions(text.replace('max=8 released', 'max=3 released'), stream=True)
        with self.assertRaises(ValueError):
            check_sessions(text)

        with self.assertRaises(ValueError):
            check_sessions(text, True, True)
        for i in (0, 1):
            marker = f'bridge configured={i}'
            text = text.replace(marker, f'hwl request id={i} rc=0 accepted=1\n'
                                f'hwl frame id={i} count=1 timestamp_ns={100+i} ready=1 error=0 flush=0\n'
                                f'bridge transfer={i} rc=0\n'
                                f'bridge queued={i} count=1 timestamp_ns={100+i} returned=1\n' + marker)
        check_sessions(text, True, True)
        for args in ((False, True), (True, False)):
            with self.assertRaises(ValueError):
                check_sessions(text, *args)
        for bad in ('100 ready', '100 returned', 'returned=1', 'bridge transfer=1', 'accepted=1'):
            with self.subTest(field=bad), self.assertRaises(ValueError):
                check_sessions(text.replace(bad, 'invalid', 1), True, True)
        for ts in ('0', '99', '100', str(2**63)):
            with self.assertRaises(ValueError):
                check_sessions(text.replace('timestamp_ns=101', 'timestamp_ns=' + ts), True, True)
        with self.assertRaises(ValueError):
            check_sessions(text + '\nbridge transfer=1 rc=0', True, True)

        burst = text
        for i in (0, 1):
            a = burst.index(f'hwl request id={i}')
            b = burst.index(f'bridge configured={i}')
            group = burst[a:b]
            burst = burst[:a] + ''.join(group.replace(f'timestamp_ns={100+i}', f'timestamp_ns={200+8*i+j}')
                                        for j in range(8)) + burst[b:]
        check_sessions(burst, True, 8)
        repeated = burst.replace('202 returned=1', '202 returned=1\nrepeat_cancel=0 capture=11 after=3\n'
                                  'repeat_ended=0 capture=11 count=3').replace(
                                      '207 returned=1', '207 returned=1\nrepeat_ended=0 capture=12 count=5').replace(
                                      '215 returned=1', '215 returned=1\nrepeat_ended=1 capture=11 count=8')
        for i in (0, 1):
            first = f'hwl request id={i}'
            repeated = repeated.replace(first, f'repeat_settings={i} bytes=247 mute_rejected=1\n' + first, 1)
        check_sessions(repeated, True, 8, True)
        for bad in (burst, repeated.replace('mute_rejected=1', 'mute_rejected=0'),
                    repeated.replace('after=3', 'after=2'), repeated.replace('12 count=5', '12 count=6'),
                    repeated.replace('11 count=8', '12 count=8'), repeated.replace('repeat_cancel=', 'other=')):
            with self.assertRaises(ValueError):
                check_sessions(bad, True, 8, True)
        with self.assertRaises(ValueError):
            check_sessions(repeated, True, 8)
        for bad in (text, burst.replace('207 returned', '208 returned'), burst.replace('208', '207'),
                    'source=synthetic\n' + burst, burst.replace('transfer=1 rc=0', 'transfer=1 rc=74', 1)):
            with self.assertRaises(ValueError):
                check_sessions(bad, True, 8)
        with self.assertRaises(ValueError):
            check_sessions(burst, True, True)

    def test_session_and_channel(self):
        with TemporaryDirectory() as tmp:
            sources = ['vdi/test_repeat.cpp', 'vdi/test_session.cpp', 'vdi/test_stream.cpp', 'nv12_test.cpp', 'nv12_sequence_test.cpp', 'queue/test.cpp']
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
