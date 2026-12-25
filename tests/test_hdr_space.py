from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.graphics.present.hdr_check import metadata

ROOT = Path(__file__).resolve().parents[1]


class HdrSpaceTest(unittest.TestCase):
    def test_window_alias_does_not_prove_buffer_type(self):
        base = ['extensions space=1 metadata=1', 'metadata called',
                'frame=0 space=1000104010 expected=4 native=30 rc=0',
                'frame=480 space=1000104010 expected=4 native=30 rc=0']
        last = 'last fmt=34 space=30 colorRc=0 type=0 typeRc=0 bytes=48 staticRc=0 match=1'
        self.assertEqual(metadata(base+[last], 'hlg', False), (True, True))
        self.assertEqual(metadata(base+[last.replace('type=0', 'type=1')], 'hlg', False), (True, False))
        for bad in (last.replace('bytes=48', 'bytes=32'), last.replace(' match=1', ''),
                    last.replace('match=1', 'match=0')):
            self.assertEqual(metadata(base+[bad], 'hlg', False), (True, False))
        missing = 'last fmt=34 space=0 colorRc=50002000 type=-1 typeRc=50002000 bytes=0 staticRc=50002000'
        self.assertEqual(metadata(base+[missing], 'hlg', False), (False, False))
        with self.assertRaises(ValueError):
            metadata(base+[last], 'pq', False)
        with self.assertRaises(ValueError):
            metadata(base+[last], 'hlg', True)

    def test_registered_patch_selects_hlg_for_both_enum_names(self):
        name = '0078-vulkan-hlg-alias.patch'
        self.assertIn('foundation/graphic/graphic_2d '+name, (ROOT/'patches/series').read_text().splitlines())
        patch = (ROOT/'patches'/name).read_text().splitlines()
        start = next(i for i, s in enumerate(patch) if s.startswith('+        const bool isHlg'))
        end = next(i for i, s in enumerate(patch) if s.endswith('::OH_VIDEO_HDR_HDR10;'))
        body = '\n'.join(s[1:] for s in patch[start:end+1])
        source = '''
        enum Space { OH_COLORSPACE_BT2020_HLG_FULL=4, OH_COLORSPACE_BT2020_PQ_FULL=5,
                     OH_COLORSPACE_DISPLAY_BT2020_HLG=30, OH_COLORSPACE_DISPLAY_BT2020_PQ=31 };
        enum OH_NativeBuffer_MetadataType { OH_VIDEO_HDR_HLG, OH_VIDEO_HDR_HDR10 };
        int choose(int colorSpace) {
            OH_NativeBuffer_MetadataType metadataType;
        ''' + body + '''
            return metadataType;
        }
        int main() { return choose(4)!=0 || choose(30)!=0 || choose(5)!=1 || choose(31)!=1; }
        '''
        with tempfile.TemporaryDirectory() as d:
            binary = Path(d)/'choose'
            subprocess.run(['c++', '-std=c++17', '-x', 'c++', '-', '-o', binary],
                           input=source, text=True, check=True)
            subprocess.run([binary], check=True)


class HdrParcelTest(unittest.TestCase):
    def test_reject_partial_or_unchanged_runs(self):
        from tools.graphics.present.metadata_parcel import verify
        old = 'format=12 reserve=0/0 read=40602000\n'
        control = old + 'format=34 reserve=0/0 read=40602000\n'
        candidate = (old + 'format=34 reserve=1/1 read=0\n'
                     'parcel keys=5 mixed-list=ok erase=ok rewrite=ok owner-released=ok\n')
        verify((control + candidate) * 3)
        for log in (control * 6, (control + candidate) * 2, (candidate + control) * 3,
                    (control + candidate.replace('1/1', '0/0')) * 3):
            with self.assertRaises(ValueError):
                verify(log)

    def test_surface_patch_order(self):
        series = (ROOT / 'patches/series').read_text().splitlines()
        project = 'foundation/graphic/graphic_surface '
        self.assertLess(series.index(project + '0031-surface-local-metadata.patch'),
                        series.index(project + '0079-panther-hdr-metadata.patch'))
