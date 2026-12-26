import os
from pathlib import Path
import subprocess
import tempfile
import unittest

if __package__:
    from .stage_session import SOURCE, stage
    from . import session_super as trial
else:
    from stage_session import SOURCE, stage
    import session_super as trial

HERE = Path(__file__).resolve().parent
REF = Path(os.getenv('GNSS_FRAMEWORK_SOURCE', HERE.parents[2]/'out/trio2/gnss-framework/reference'))


class SessionTests(unittest.TestCase):
    def test_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'input'
            out = Path(tmp)/'out'
            (root/SOURCE).parent.mkdir(parents=True)
            (root/SOURCE).write_bytes(b'other')
            with self.assertRaisesRegex(ValueError, 'panther'):
                stage(root, out, 'different')
            with self.assertRaisesRegex(ValueError, 'outside'):
                stage(root, root/'copy', 'panther')
            with self.assertRaisesRegex(ValueError, 'revision'):
                stage(root, out, 'panther')
            self.assertFalse(out.exists())

    def test_image_delta(self):
        attrs = (0o644, 0, 0, ('system_lib_file',))
        before = {trial.PATH: ('file', trial.STOCK, *attrs)}
        after = {trial.PATH: ('file', trial.CANDIDATE, *attrs)}
        trial.compare(before, after)
        for changed in (before, {}, {**after, '/system/extra': ()},
                        {trial.PATH: ('file', trial.CANDIDATE, 0o755, *attrs[1:])},
                        {trial.PATH: ('file', trial.CANDIDATE, *attrs[:-1], ())}):
            with self.assertRaises(ValueError):
                trial.compare(before, changed)

    def test_panther_service_names(self):
        root = HERE.parents[2]/'out/trio2/gnss01'
        if not (REF/SOURCE).is_file() or not all((root/n).is_file() for n in ('system.img', 'vendor.img')):
            self.skipTest('requires pinned framework source and gnss01 images')
        debugfs = os.environ.get('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs')
        def read(part, path):
            return subprocess.run([debugfs, '-R', 'cat '+path, root/(part+'.img')],
                                  capture_output=True, check=True).stdout
        hcb = read('vendor', '/etc/hdfconfig/hdf_default.hcb')
        framework = (REF/SOURCE).read_text()
        for feature in ('gnss', 'agnss', 'geofence'):
            service = feature+'_interface_service'
            self.assertIn(f'{feature.upper()}_SERVICE_NAME = "{service}"', framework)
            proxy = read('system', f'/system/lib64/liblocation_{feature}_proxy_2.0.z.so')
            self.assertIn(service.encode()+b'\0', proxy)
            self.assertEqual(service.encode()+b'\0' in hcb, feature == 'gnss')

    def test_staged_session(self):
        self.compile_session(False)

    def test_stop_recovery(self):
        self.compile_session(True)

    def compile_session(self, recovery):
        if not (REF/SOURCE).is_file():
            self.skipTest('requires pinned gnss_ability.cpp')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = stage(REF, root/'candidate', 'panther', recover_stop=recovery)
            staged = source.read_text()
            def method(start, end):
                begin = staged.index(start)
                return staged[begin:staged.index(end, begin)]
            (root/'staged.inc').write_text(
                method('constexpr int PANTHER_STOP_PENDING', 'constexpr uint32_t WAIT_MS') +
                method('bool GnssAbility::CheckIfHdiConnected()', 'void GnssAbility::OnStart()') +
                method('void GnssAbility::OnStop()', 'bool GnssAbility::Init()') +
                method('bool GnssAbility::ConnectHdi()', 'bool GnssAbility::RemoveHdi()') +
                method('bool GnssAbility::EnableGnss()', 'void GnssAbility::DisableGnss()') +
                method('void GnssAbility::RequestRecord(', 'void GnssAbility::SendConnectHdiEvent') +
                method('void GnssAbility::ReportGnssSessionStatus(', 'void GnssAbility::ReportCachedLocation') +
                method('bool GnssAbility::IsGnssEnabled()', 'void GnssAbility::RestGnssWorkStatus') +
                method('void GnssAbility::StartGnss()', 'int64_t GnssAbility::GetReportingPeriodSecParam'))
            exe = root/'session'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-Wno-unused-variable',
                            '-DTEST_STOP_RECOVERY=' + str(int(recovery)),
                            '-I'+str(root), HERE/'session_test.cpp', '-o', exe], check=True)
            subprocess.run([exe], check=True, timeout=5)


if __name__ == '__main__':
    unittest.main()
