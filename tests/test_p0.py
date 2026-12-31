from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import p0_filesystem as fs
from phone_inventory import parse


def elf(debug=b'1234'):
    data=bytearray(256)
    data[:6]=b'\x7fELF\x02\x01'
    struct.pack_into('<Q',data,32,64)
    struct.pack_into('<HHHHH',data,54,56,1,64,4,2)
    struct.pack_into('<IIQQQQQQ',data,64,1,5,0,0,0,200,200,4096)
    data[128:144]=struct.pack('<III4s',4,16,3,b'GNU\x00')
    names=b'\0.note.gnu.build-id\0.gnu_debugdata\0'
    data[201:201+len(names)] = names
    content=b'\xfd7zXZ\x00'+debug
    data+=content+bytes(-len(content)%8)
    struct.pack_into('<Q',data,40,len(data))
    data+=bytes(64)
    for name,typ,flags,offset,size in [(1,7,2,128,32),(0,3,0,201,len(names)),
                                       (names.index(b'.gnu_debugdata'),1,0,256,len(content))]:
        data+=struct.pack('<IIQQQQIIQQ',name,typ,flags,0,offset,size,0,0,1,0)
    return data


class Parity(unittest.TestCase):
    def test_only_build_id(self):
        a=elf()
        b=a.copy()
        b[145]=42
        self.assertIsNotNone(fs.normalized(a))
        self.assertEqual(fs.normalized(a),fs.normalized(b))
        b[168]=1
        self.assertNotEqual(fs.normalized(a),fs.normalized(b))

    def test_nonloaded_debug(self):
        a,b=elf(),elf(b'a longer debugging record')
        self.assertIsNotNone(fs.stripped_identity(a))
        self.assertNotEqual(fs.normalized(a),fs.normalized(b))
        self.assertEqual(fs.stripped_identity(a),fs.stripped_identity(b))
        b[192]=1
        self.assertNotEqual(fs.stripped_identity(a),fs.stripped_identity(b))
        struct.pack_into('<Q',b,64+32,258)
        self.assertIsNone(fs.stripped_identity(b))

    def test_truncated_capture(self):
        with self.assertRaisesRegex(ValueError,'truncated'):
            parse('','')

    def test_no_silent_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/'system/a'
            src.parent.mkdir()
            src.write_bytes(b'old')
            expected=fs.digest(src)
            layout={'system:/system/a':dict(origin='base',sha256=expected)}
            def check():
                return fs.plan(layout,root/'packages',root/'components',root,None)[1]['system/a']['status']
            self.assertEqual(check(),'missing')
            dst=root/'packages/system/a'
            dst.parent.mkdir(parents=True)
            dst.write_bytes(b'new')
            self.assertEqual(check(),'different')
            dst.write_bytes(b'old')
            self.assertEqual(check(),'exact')

    def test_pinned_layout(self):
        entries=fs.load()
        self.assertEqual(len(entries),5700)
        self.assertEqual(sum('sha256' in e for e in entries.values()),4994)
        self.assertEqual(sum('target' in e for e in entries.values()),312)
        for line in (ROOT/'baselines/phone-p0.sha256').read_text().splitlines():
            h,p=line.split()
            key='system:/'+p if p.startswith('system/') else 'vendor:'+p[6:]
            self.assertEqual(entries[key]['sha256'],h)
            self.assertEqual(entries[key]['origin'],'adaptation')
        self.assertIn('cap',entries['system:/system/bin/hdcd'])
        self.assertIn('cap',entries['system:/system/bin/hiperf'])

    def test_comparison_is_explicit_and_records_rejected_input(self):
        from unittest.mock import patch
        import json
        with tempfile.TemporaryDirectory() as wd:
            root=Path(wd)
            current=root/'packages/system/file'
            ref=root/'baseline/system/file'
            for path in (current,ref):
                path.parent.mkdir(parents=True)
            ref.write_bytes(b'on device')
            current.write_bytes(b'new build')
            layout={'system:/system/file':dict(origin='base',sha256=fs.digest(ref))}
            def audit(comparison=None):
                fs.assemble(root,root/'packages',root/'none',root/'baseline',None,
                            audit=True,comparison=comparison)
            with patch.object(fs,'load',return_value=layout):
                with self.assertRaisesRegex(ValueError,'unresolved'):
                    audit()
                audit(root/'baseline')
                detail=json.loads((root/'provenance.json').read_text())['system/file']
                self.assertEqual(detail['origin'],'reference_only')
                self.assertEqual(detail['rejected']['sha256'],fs.digest(current))
                ref.write_bytes(b'wrong')
                with self.assertRaisesRegex(ValueError,'unresolved'):
                    audit(root/'baseline')

    def test_development_rs_requires_exact_component_and_survives_comparison(self):
        import json
        from unittest.mock import patch
        name = 'system/lib64/librender_service.z.so'
        with tempfile.TemporaryDirectory() as wd:
            root = Path(wd)
            ref = root/'reference'/name
            built = root/'components'/name
            for path in (ref, built):
                path.parent.mkdir(parents=True)
            ref.write_bytes(b'old service')
            built.write_bytes(b'new service')
            original = fs.digest(ref)
            candidate = fs.digest(built)
            layout = {'system:/'+name: dict(origin='adaptation', sha256=original)}

            def run(expected):
                fs.assemble(root, root/'packages', root/'components', root/'reference', None,
                            audit=True, comparison=root/'reference', dev_rs_sha256=expected)
                return json.loads((root/'provenance.json').read_text())[name]

            with patch.object(fs, 'load', return_value=layout):
                self.assertEqual(run(None)['origin'], 'reference_only')
                self.assertEqual(run(candidate), dict(origin='adaptation', status='development',
                                                       sha256=candidate, baseline=original))
                for wrong in (original, '0'*64, ''):
                    with self.assertRaisesRegex(ValueError, 'RenderService'):
                        run(wrong)
                built.unlink()
                with self.assertRaisesRegex(ValueError, 'RenderService'):
                    run(original)
