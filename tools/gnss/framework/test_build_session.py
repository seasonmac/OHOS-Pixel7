"""Exercise both build variants with real Ninja compdb and a recording compiler."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import build_session as build, stage_session as staging
    from .test_session import REF
else:
    import build_session as build
    import stage_session as staging
    from test_session import REF


@unittest.skipUnless((REF/staging.SOURCE).is_file(), 'requires pinned gnss_ability.cpp')
class IsolatedBuild(unittest.TestCase):
    def test_wrong_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            local = base/'session.patch'
            shutil.copyfile(staging.PATCH, local)
            recovery = local.with_name('stop_recovery.patch')
            recovery.write_text(staging.PATCH.with_name(recovery.name).read_text().replace(
                'A disconnected broker', 'An unrelated change'))
            with patch.object(staging, 'PATCH', local):
                with self.assertRaisesRegex(ValueError, 'unexpected source after stop_recovery.patch'):
                    staging.stage(REF, base/'candidate', 'panther', True)
                self.assertFalse((base/'candidate').exists())
                recovery.unlink()
                self.assertEqual(build.digest(staging.stage(REF, base/'plain', 'panther')), staging.SESSION_SOURCE)

    @unittest.skipUnless(shutil.which('ninja'), 'requires Ninja')
    def test_build_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base/'tree'
            cwd = root/'out/panther'
            ninja = root/'prebuilts/build-tools/linux-x86/bin/ninja'
            ninja.parent.mkdir(parents=True)
            ninja.symlink_to(shutil.which('ninja'))
            (root/build.SOURCE).parent.mkdir(parents=True)
            shutil.copyfile(REF/build.SOURCE, root/build.SOURCE)
            (cwd/build.TARGET).parent.mkdir(parents=True)
            (cwd/build.TARGET).write_bytes(b'stock')
            (cwd/build.BASE).mkdir(parents=True)
            (cwd/'toolchain.ninja').write_text(
                'rule stamp\n  command = touch $out\n'
                'rule cxx\n  command = clang++ -MF $out.d -c $in -o $out\n'
                'rule solink\n  command = link-wrapper -- clang++ @"$out.rsp" -o $out\n'
                '  rspfile = $out.rsp\n  rspfile_content = $in\n')
            (cwd/build.BASE/'lbsservice_gnss.ninja').write_text(
                f'build {build.OBJECT}: cxx ../../{build.SOURCE}\n'
                f'build {build.TARGET}: solink {build.OBJECT}\n')
            real = subprocess.run

            def record(cmd, **kwargs):
                tool = Path(cmd[0]).name
                if tool in ('llvm-nm', 'llvm-readelf'):
                    return subprocess.CompletedProcess(cmd, 0, stdout='ABI\n')
                if tool not in ('clang++', 'llvm-strip'):
                    return real(cmd, **kwargs)
                dst = Path(cmd[cmd.index('-o')+1])
                self.assertFalse(dst.is_relative_to(root))
                if '-c' in cmd:
                    overlay = json.loads(Path(cmd[cmd.index('-ivfsoverlay')+1]).read_text())
                    entry, = overlay['roots']
                    self.assertEqual(Path(entry['name']), root/build.SOURCE)
                    self.assertEqual(Path(cmd[cmd.index('-MF')+1]), dst.parent/'deps.d')
                    dst.write_text(build.digest(Path(entry['external-contents'])))
                elif tool == 'llvm-strip':
                    shutil.copyfile(cmd[-1], dst)
                elif str(build.OBJECT) in cmd:
                    dst.write_bytes(b'baseline')
                else:
                    self.assertIn(str(dst.parent/'gnss_ability.o'), cmd)
                    shutil.copyfile(dst.parent/'gnss_ability.o', dst)
                return subprocess.CompletedProcess(cmd, 0)

            with patch.object(build, 'STOCK', build.digest(cwd/build.TARGET)), patch.object(subprocess, 'run', record):
                for recovery, expected in [(False, staging.SESSION_SOURCE), (True, staging.RECOVERY_SOURCE)]:
                    out = base/str(recovery)
                    with patch('builtins.print'):  # Never display test doubles as DSO checksums.
                        build.build(root, out, recover_stop=recovery)
                    manifest = json.loads((out/'build.json').read_text())
                    self.assertIs(manifest['recover_stop'], recovery)
                    self.assertEqual(len(manifest['patches']), 1 + int(recovery))
                    self.assertEqual(manifest['patches'][-1]['result_sha256'], expected)
                    self.assertEqual((out/'candidate'/build.LIB).read_text(), expected)
                    self.assertEqual(manifest['candidate_sha256'], build.digest(out/'candidate'/build.LIB))
                self.assertEqual(build.digest(root/build.SOURCE), staging.PIN)


if __name__ == '__main__':
    unittest.main()
