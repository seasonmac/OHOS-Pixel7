import unittest

from tools.camera.hwl import check


LOG = """23855815-64f8-41f9-b707-f2723b8a2554
965
964
hwl isolated uid=65534 binder=absent configs=0
hwl create begin
hwl property ro.board.platform=gs201
hwl property ro.boot.hw.soc.rev=2
hwl create returned nonnull=1
hwl exit=0
RESTORED
"""


class HwlTest(unittest.TestCase):
    def test_accepted(self):
        check(LOG)

    def test_incomplete_or_failed(self):
        for old, new in [('965', ''), ('absent', 'present'), ('gs201', 'gs101'),
                         ('rev=2', 'rev=16'), ('nonnull=1', 'nonnull=0'),
                         ('exit=0', 'exit=7'), ('RESTORED', ''),
                         ('hwl exit', 'hwl abort failure\nhwl exit')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(LOG.replace(old, new))

    def test_configuration(self):
        from tools.camera.hwl_config import include
        check(LOG.replace('configs=0', 'configs=1'), config=True)
        with self.assertRaises(ValueError):
            check(LOG, config=True)
        self.assertTrue(include('etc/lib64/camera', 'panther_fallback_map.binarypb'))
        self.assertTrue(include('etc/camera', 'csis_phy_link_phy_settings.binarypb'))
        self.assertTrue(include('usr/share', 'stage_detector_model.tflite'))
        for directory, name in [('etc/lib64/camera', 'cloudripper_sensor_bringup.binarypb'),
                                ('etc/camera', '../secret.binarypb'), ('usr/share', 'libfoo.so'),
                                ('bin', 'panther_fallback_map.binarypb')]:
            self.assertFalse(include(directory, name))

    def test_private_lwis(self):
        log = LOG.replace('configs=0', 'configs=1').replace(
            'hwl isolated', 'hwl lwis idle=24 bound=24\nhwl isolated').replace(
            'RESTORED', 'hwl lwis idle=24 bound=0\nRESTORED')
        check(log, config=True, lwis=True)
        for old in ('bound=24', 'bound=0', 'configs=1'):
            with self.assertRaises(ValueError):
                check(log.replace(old, 'bad'), config=True, lwis=True)

    def test_private_binder(self):
        log = LOG.replace('hwl isolated uid=65534 binder=absent configs=0',
                          'hwl lwis idle=24 bound=24\n'
                          'hwl binderfs private=1 protocol=8 manager=absent\n'
                          'hwl isolated uid=65534 binder=private configs=1').replace(
                              'RESTORED', 'hwl lwis idle=24 bound=0\nRESTORED')
        check(log, True, True, True)
        for old in ('binder=private', 'manager=absent', 'protocol=8', 'bound=0'):
            with self.assertRaises(ValueError):
                check(log.replace(old, 'wrong'), True, True, True)
