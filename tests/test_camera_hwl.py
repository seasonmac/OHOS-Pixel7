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

    def mali_log(self):
        log = LOG.replace('hwl isolated uid=65534 binder=absent configs=0',
                          'hwl mali sysfs=10:105\n'
                          'hwl lwis idle=24 bound=24\n'
                          'hwl binderfs private=1 protocol=8 manager=absent\n'
                          'hwl mali private=1 node=10:105 access=rw\n'
                          'hwl isolated uid=65534 binder=private configs=1').replace(
                              'RESTORED', 'hwl lwis idle=24 bound=0\nRESTORED').replace(
                              'hwl exit=0', 'hwl ids rc=0 count=2\nhwl id index=0 value=0\n'
                              'hwl id index=1 value=1\nhwl exit=0')
        return log

    def test_mali_ids(self):
        log = self.mali_log()
        check(log, True, True, True, True)
        check(log.replace('10:105', '10:106'), True, True, True, True)
        for old, new in [('sysfs=10:105', 'sysfs=10:106'), ('10:105', '11:105'), ('10:105', '10:1048576'),
                         ('hwl mali sysfs=10:105', 'hwl mali sysfs=10:105\nhwl mali sysfs=10:105')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(log.replace(old, new), True, True, True, True)
        for old, new in [('rc=0', 'rc=1'), ('count=2', 'count=0'), ('count=2', 'count=1'),
                         ('value=1', 'value=0'), ('index=0', 'index=1'), ('node=10:105', 'missing'),
                         ('value=1', 'value=4294967296'), ('value=0', 'value=-1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(log.replace(old, new), True, True, True, True)
        full = log.replace('hwl lwis idle=24 bound=24',
                           'hwl Janeiro bound\nhwl GXP bound\nhwl lwis idle=24 bound=24\n'
                           'hwl edgetpu class=janeiro private=1 dev=490:0\n'
                           'hwl gxp class=gxp private=1 dev=489:0').replace(
                               'hwl create begin', 'hwl create begin\nhwl path open errno=0 /dev/gxp\n'
                               'hwl property persist.vendor.camera.segmenter.enable_dsp=false\n'
                               'Rectiface creates CL segmenter.').replace(
                                   'RESTORED', 'hwl firmware path restored\nREBOOT_REQUIRED')
        check(full, True, True, True, True, True, True, True)
        for missing in ('GXP bound', 'class=gxp', 'errno=0', 'enable_dsp=false',
                        'CL segmenter.', 'firmware path restored', 'REBOOT_REQUIRED', 'value=1'):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                check(full.replace(missing, 'absent'), True, True, True, True, True, True, True)

    def test_metadata(self):
        rows = 'hwl wrapped valid=1 moved=1\n' + ''.join(
            f'hwl device id={i} rc=0 valid=1\n'
            f'hwl characteristics id={i} rc=0 valid=1\n'
            f'hwl tags id={i} rc=0/0/0/0\n'
            f'hwl metadata id={i} facing={1-i} orientation=90 active=0,0,4000,3000 entries=300 streams=2\n'
            f'hwl output id={i} format=34 size=640x480\n'
            f'hwl output id={i} format=35 size=640x480\n'
            f'hwl device released id={i} result=0\n'
            for i in (0, 1))
        log = self.mali_log().replace('hwl exit=0', rows + 'hwl exit=0')
        check(log, True, True, True, True, metadata=True)
        for old, new in [(rows, ''), (rows, rows * 2), ('moved=1', 'moved=0'),
                         ('valid=1', 'valid=0'), ('0/0/0/0', '0/0/0/1'),
                         ('facing=1', 'facing=0'), ('orientation=90', 'orientation=91'),
                         ('4000,3000', '4000,0'), ('entries=300', 'entries=3'), ('streams=2', 'streams=3'),
                         ('format=35', 'format=34'), ('640x480', '0x480'), ('output id=1', 'output id=0'),
                         ('released id=0 result=0', 'released id=0 result=1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(log.replace(old, new), True, True, True, True, metadata=True)
        sessions = log
        for i in (0, 1):
            end = f'hwl device released id={i}'
            sessions = sessions.replace(end, f'hwl session begin id={i}\nhwl session id={i} rc=0 valid=1\n'
                                        f'hwl session released id={i}\n{end}')
        check(sessions, True, True, True, True, metadata=True, session=True)
        for invalid in (log, sessions.replace('session id=0 rc=0', 'session id=0 rc=-38'),
                        sessions.replace('session released id=1', 'session released id=0')):
            with self.assertRaises(ValueError):
                check(invalid, True, True, True, True, metadata=True, session=True)
        with self.assertRaises(ValueError):
            check(sessions, True, True, True, True, metadata=True)
        mapped = sessions.replace('hwl session id=0', 'hwl allocator pixel local=1\n'
                                  'hwl mapper pixel loaded\nhwl session id=0')
        check(mapped, True, True, True, True, metadata=True, session=True, mapper=True)
        for marker in ('local=1', 'pixel loaded'):
            with self.assertRaises(ValueError):
                check(mapped.replace(marker, ''), True, True, True, True, metadata=True,
                      session=True, mapper=True)
        configured = mapped.replace('hwl isolated', 'hwl power dispatch remote=1 ok=1 supported=0 death=0\n'
                                    'hwl isolated')
        for i in (0, 1):
            end = f'hwl session released id={i}'
            configured = configured.replace(end, f'hwl configure begin id={i} stream=0 format=35 size=640x480\n'
                                            f'hwl configure id={i} rc=0 single=1\n'
                                            f'hwl configured id={i} stream=0 format=35 max=3 producer=1 consumer=0\n{end}')
        flags = dict(metadata=True, session=True, mapper=True, configure=True)
        check(configured, True, True, True, True, **flags)
        frames = configured
        for i in (0, 1):
            end = f'hwl session released id={i}'
            frames = frames.replace(end, f'hwl buffer id={i} allocation=0 managed=1\n'
                                    f'hwl request id={i} rc=0 accepted=1\n'
                                    f'hwl pool id={i} capacity=3 issued=2 returned_mask=3\n'
                                    f'hwl frame id={i} count=1 timestamp_ns={987654321+i} ready=1 error=0 flush=0\n{end}')
        check(frames, True, True, True, True, frame=True, **flags)
        for marker in ('death=0', 'max=3', 'single=1', 'allocation=0', 'accepted=1', 'timestamp_ns=987654321',
                       'ready=1', 'flush=0', 'error=0'):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                check(frames.replace(marker, 'bad'), True, True, True, True, frame=True, **flags)
        for old, new in [('issued=2', 'issued=0'), ('issued=2', 'issued=4'), ('capacity=3', 'capacity=2'),
                         ('max=3', 'max=8'), ('managed=1', 'managed=0'), ('returned_mask=3', 'returned_mask=1'),
                         ('returned_mask=3', 'returned_mask=7'), ('pool id=1', 'pool id=0'),
                         ('987654322', '987654321'), ('987654322', '987654320'), ('987654321', '0'),
                         ('frame id=1 count=1', 'frame id=1 count=2'), ('frame id=1', 'frame id=0'),
                         ('frame id=0', 'missing id=0'), ('facing=1', 'facing=0'),
                         ('RESTORED', 'hwl frame id=1 count=1 timestamp_ns=987654323 ready=1 error=0 flush=0\nRESTORED')]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                check(frames.replace(old, new), True, True, True, True, frame=True, **flags)
        single = frames.replace('managed=1', 'managed=0').replace(
            'capacity=3 issued=2 returned_mask=3', 'capacity=1 issued=1 returned_mask=1')
        check(single, True, True, True, True, frame=True, **flags)
        full = frames.replace('max=3', 'max=8').replace(
            'capacity=3 issued=2 returned_mask=3', 'capacity=8 issued=8 returned_mask=255')
        check(full, True, True, True, True, frame=True, **flags)

        burst = frames
        for i in (0, 1):
            a = burst.index(f'hwl buffer id={i}')
            b = burst.index(f'hwl session released id={i}')
            group = burst[a:b]
            burst = burst[:a] + ''.join(group.replace(str(987654321+i), str(100+8*i+j))
                                        for j in range(8)) + burst[b:]
        check(burst, True, True, True, True, frame=True, burst=True, **flags)
        kit = burst
        for i in (0, 1):
            tags = f'hwl tags id={i}'
            kit = kit.replace(tags, f'hwl partial_count id={i} count=2\n{tags}')
        check(kit, True, True, True, True, frame=True, burst=True, kit=True, **flags)
        with self.assertRaises(ValueError):
            check(burst, True, True, True, True, frame=True, burst=True, kit=True, **flags)
        streaming = frames
        for i, count in enumerate((25, 26)):
            tags = f'hwl tags id={i}'
            streaming = streaming.replace(tags, f'hwl partial_count id={i} count=2\n{tags}')
            a = streaming.index(f'hwl buffer id={i}')
            b = streaming.index(f'hwl session released id={i}')
            group = streaming[a:b]
            streaming = streaming[:a] + ''.join(group.replace(str(987654321+i), str(100+120*i+j))
                                                   for j in range(count)) + streaming[b:]
        check(streaming, True, True, True, True, frame=True, burst=True, stream=True, **flags)
        for bad in (burst, streaming.replace('partial_count id=1 count=2', 'partial_count id=1 count=0'),
                    streaming.replace('hwl partial_count id=0 count=2\n', ''), streaming.replace('124 ready', '123 ready'), streaming.replace('returned_mask=3', 'returned_mask=1', 1)):
            with self.assertRaises(ValueError):
                check(bad, True, True, True, True, frame=True, burst=True, stream=True, **flags)

        for bad in (frames, burst.replace('107 ready', '108 ready'), burst.replace('managed=1', 'managed=0', 1),
                    burst.replace('returned_mask=3', 'returned_mask=1', 1)):
            with self.assertRaises(ValueError):
                check(bad, True, True, True, True, frame=True, burst=True, **flags)
        with self.assertRaises(ValueError):
            check(burst, True, True, True, True, frame=True, **flags)
