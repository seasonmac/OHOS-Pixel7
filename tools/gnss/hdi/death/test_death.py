import os
from pathlib import Path
import subprocess
import tempfile
import unittest

if __package__:
    from .stage import stage, TARGET
else:
    from stage import stage, TARGET

HERE = Path(__file__).resolve().parent
REF = Path(os.getenv('GNSS_HDI_SOURCE', HERE.parents[3]/'out/trio2/reference'))


def part(text, first, last):
    return text[text.index(first):text.index(last, text.index(first))]


class DeathTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_scope(self):
        with self.assertRaises(ValueError):
            stage(REF, self.root/'test', 'other-device')
        with self.assertRaises(ValueError):
            stage(REF, self.root, 'panther')
        dummy = self.root/TARGET
        dummy.mkdir(parents=True)
        (dummy/'gnss_interface_impl.cpp').write_text('unexpected version')
        with self.assertRaisesRegex(ValueError, 'source mismatch'):
            stage(self.root, self.root/'output', 'panther')

    def patched(self):
        if not (REF/TARGET).is_dir():
            self.skipTest('needs pinned OHOS peripheral GNSS source')
        return stage(REF, self.root/'output', 'panther')

    def test_lifecycle(self):
        src = self.patched()
        h = (src/'gnss_interface_impl.h').read_text()
        cpp = (src/'gnss_interface_impl.cpp').read_text()
        (self.root/'patched.inc').write_text(
            part(h, 'class GnssCallBackDeathRecipient :', '} // V2_0') +
            part(cpp, 'std::mutex g_mutex;', '} // namespace') +
            part(cpp, 'GnssInterfaceImpl::~', 'int32_t GnssInterfaceImpl::SetGnssConfigPara') +
            part(cpp, 'int32_t GnssInterfaceImpl::EnableGnss(', 'int32_t GnssInterfaceImpl::SetGnssReferenceInfo') +
            part(cpp, 'void GnssInterfaceImpl::ResetGnss()', '} // V2_0'))
        exe = self.root/'lifecycle'
        subprocess.run(['c++', '-std=c++17', '-DEMULATOR_ENABLED', '-pthread', '-Wall', '-Wextra',
                        '-Werror', '-I'+str(self.root), HERE/'lifecycle.cpp', '-o', exe], check=True)
        subprocess.run([exe], timeout=5, check=True)

    def test_private_link(self):
        sdk = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
        headers = Path(os.getenv('GNSS_OHOS_HEADERS', 'out/p1-preset/live/ohos'))
        image = Path(os.getenv('SYSTEM_IMG', 'out/p2-meta/images/system.img'))
        if not all(p.exists() for p in (sdk/'llvm/bin/clang++', headers, image, REF/TARGET)):
            self.skipTest('needs private source, SDK 23, headers and system image')
        outputs = []
        for name in ('first', 'second'):
            out = self.root/name
            subprocess.run(['bash', HERE/'link.sh', out], check=True)
            outputs.append((out/'candidate.so').read_bytes())
        self.assertEqual(outputs[0], outputs[1])
        symbols = subprocess.check_output([sdk/'llvm/bin/llvm-nm', '-D', out/'candidate.so'], text=True)
        for symbol in ('__cfi_check', 'GnssInterfaceImplGetInstance'):
            self.assertIn(' T '+symbol+'\n', symbols)
        self.assertIn(' U __cfi_slowpath', symbols)

    def test_complete_translation_unit(self):
        src = self.patched()
        sdk = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
        headers = Path(os.getenv('GNSS_OHOS_HEADERS', 'out/p1-preset/live/ohos'))
        if not (sdk/'llvm/bin/clang++').is_file() or not headers.is_dir():
            self.skipTest('needs SDK 23 and system headers')
        subprocess.run(['bash', HERE/'compile.sh', src, self.root/'impl.o'], check=True)


if __name__ == '__main__':
    unittest.main()
