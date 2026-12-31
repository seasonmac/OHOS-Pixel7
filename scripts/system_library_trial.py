"""Build a sparse super with one pinned system library change, without device access."""
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from phone162 import PARTS, geometry as read_geometry, require, super_image
from phone_p0 import digest, install
from rs_incremental import require_hash, snapshot


@dataclass(frozen=True)
class LibraryTrial:
    source: str
    baseline: dict
    path: str
    stock: str
    candidate: str

    def compare(self, before, after):
        delta = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
        require(delta == {self.path}, 'unexpected system changes '+str(sorted(delta)[:6]))
        require(before.get(self.path, ())[:5] == ('file', self.stock, 0o644, 0, 0), 'wrong stock library')
        require(after.get(self.path) == ('file', self.candidate, *before[self.path][2:]), 'wrong library payload or metadata')

    def build(self, current, lp, library, dest):
        require(not dest.exists() and not dest.is_symlink(), 'destination exists')
        require_hash(library, self.candidate)
        for name, sha in self.baseline.items():
            require_hash(lp if name == 'lp.bin' else current/name, sha)
        data = lp.read_bytes()
        geometry = read_geometry(data)
        with TemporaryDirectory(dir=dest.parent) as tmp:
            out = Path(tmp)/'images'
            out.mkdir()
            for part in PARTS:
                name = part+'.img'
                shutil.copyfile(current/name, out/name)
                require_hash(out/name, self.baseline[name])
            system = out/'system.img'
            before = snapshot(system)
            src = Path(tmp)/self.path[1:]
            src.parent.mkdir(parents=True)
            shutil.copyfile(library, src)
            entry = dict(mode='0o100644', uid=0, gid=0, sha256=self.candidate, label='u:object_r:system_lib_file:s0')
            install(system, 'system', Path(tmp), {self.path: entry})
            self.compare(before, snapshot(system))
            super_image(out, data, geometry)
            result = {p.name: digest(p) for p in sorted(out.glob('*.img'))}
            require({k for k, v in result.items() if self.baseline.get(k) != v} == {'system.img', 'super.img'},
                    'partition difference')
            require_hash(lp, self.baseline['lp.bin'])
            report = dict(source=self.source, input=self.baseline, output=result, geometry=geometry,
                          device_tested=False, system_changes={self.path: self.candidate})
            (out/'super.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
            (out/'SHA256SUMS').write_text(''.join(f'{sha}  {name}\n' for name, sha in result.items()))
            out.rename(dest)
            print('super.img', result['super.img'])
