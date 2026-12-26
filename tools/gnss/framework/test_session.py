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

    def test_staged_session(self):
        if not (REF/SOURCE).is_file():
            self.skipTest('requires pinned gnss_ability.cpp')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            staged = stage(REF, root/'candidate', 'panther').read_text()
            def method(start, end):
                begin = staged.index(start)
                return staged[begin:staged.index(end, begin)]
            (root/'staged.inc').write_text(
                method('constexpr int PANTHER_STOP_PENDING', 'constexpr uint32_t WAIT_MS') +
                method('void GnssAbility::RequestRecord(', 'void GnssAbility::SendConnectHdiEvent') +
                method('void GnssAbility::ReportGnssSessionStatus(', 'void GnssAbility::ReportCachedLocation') +
                method('bool GnssAbility::IsGnssEnabled()', 'void GnssAbility::RestGnssWorkStatus') +
                method('void GnssAbility::StartGnss()', 'int64_t GnssAbility::GetReportingPeriodSecParam'))
            exe = root/'session'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-Wno-unused-variable',
                            '-I'+str(root), HERE/'session_test.cpp', '-o', exe], check=True)
            subprocess.run([exe], check=True, timeout=5)


if __name__ == '__main__':
    unittest.main()
