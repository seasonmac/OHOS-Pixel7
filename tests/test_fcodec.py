import unittest
from tools.video.check_fcodec import verify


class FactoryTest(unittest.TestCase):
    def test_codec_selection(self):
        from tools.video.check_fcodec import verify_selection
        avc = ('selection mime=video/avc names=2 first=OMX.Exynos.AVC.Decoder '
               'found=OMX.Exynos.AVC.Decoder hardware=OMX.Exynos.AVC.Decoder rc=0')
        hevc = avc.replace('AVC', 'HEVC').replace('/avc names=2', '/hevc names=1')
        markers = ['selection mime=video/hevc names=0 first=- found= hardware= rc=63569942',
                   avc, 'baseline verified', hevc]
        verify_selection(markers, 'hevc')
        verify_selection(markers[:3] + [avc], 'h264')
        for bad in [markers[1:], markers[::-1], markers[:3] + [avc],
                    markers[:3] + [hevc.replace('rc=0', 'rc=1')], markers[:3] + [hevc.replace('OMX.', 'OMX_')]]:
            with self.assertRaises(ValueError):
                verify_selection(bad, 'hevc')

    def test_surface_seek(self):
        ref = [bytes([i % 256]) * 72 for i in range(720)]

        def frames(a, b):
            return ''.join(f'frame {i} {round(i*1000000/30)} {ref[i].hex()}\n' for i in range(a, b))

        log = ('356: 0 0 0 0 0 0 0 0 MFC-0\nDEC Normal, HEVC Encoded Stream\nrc=0\n'
               'capability\nmain10 rejected\nsurface\nstarted\nsurface stride=1920 size=3112960 fmt=24 ts=0\n'
               + frames(0, 377) + 'flush sent=394 restart=360\n' + frames(360, 720)
               + 'done\n356: 769 0 0 0 0 0 0 0 MFC-0\nnum_inst: 0,')
        self.assertEqual(verify(log, ref, 'seek'), (769, 737))
        for old, new in [('HEVC', 'H264'), ('sent=394', 'sent=377'), ('main10 rejected', ''),
                         ('restart=360', 'restart=0'), ('fmt=24', 'fmt=25'), ('frame 719', 'frame 718'),
                         ('frame 360 12000000', 'frame 360 0'), ('33333 01', '33333 02'), ('done', 'fail')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify(log.replace(old, new), ref, 'seek')

    def test_factory_allocates_with_patched_header(self):
        import json
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from ports.phone import build_components as build

        mapping = json.loads((build.HERE/'sources.json').read_text())
        factory = mapping['fcodec/fcodec_api.cpp']
        self.assertEqual(factory[1], factory[2])
        names = ['fcodec', 'fcodec_api', 'fcodec_capability_register']
        src = 'foundation/multimedia/av_codec/services/engine/codec/video/fcodec'
        spec = 'include_dirs = -I../../' + src + '/include\n'
        spec += ''.join(f'build obj/{n}.o: cxx ../../{src}/{n}.cpp\n' for n in names)
        spec += 'build libfcodec.z.so: solink ' + ' '.join(f'obj/{n}.o' for n in names) + ' | stamp\n'
        rules = ''.join(f'rule {key}\n  command = fake\n' for key in ['cc', 'cxx', 'solink'])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            port = work/'fcodec'
            port.mkdir()
            with patch.object(build, 'ninja', return_value=spec), patch.object(Path, 'read_text', return_value=rules):
                build.generate(work, mapping, 'fcodec')
            api = (port/'fcodec_api.ninja').read_text()
            self.assertIn(f'include_dirs = -I{port} ', api)
            self.assertIn(f'build {port}/fcodec_api.o: cxx {port}/fcodec_api.cpp', api)
            link = (port/'all.ninja').read_text().split(': solink ')[1].split()
            self.assertIn(str(port/'fcodec_api.o'), link)
            self.assertNotIn('obj/fcodec_api.o', link)
