"""Generate the authorized Panther Mali permissions from a known OHOS tree."""
from pathlib import Path
import hashlib
import sys

def apply(src, dst):
    for name,digest,edits,mode in [
        ('ueventd.config','8f26c7e177bba10e119725b5773a55201c98fba731f94e1d6759b94b73986926',
         [(b'/dev/mali0 0600 1003 1000',b'/dev/mali0 0660 1003 3099')],0o644),
        ('init/graphic.cfg','239988befc89c13f0b09cdc07536466d5bf47971dfec134602ca24a32fac2b80',
         [(b'chmod 666 /dev/mali0',b'chmod 660 /dev/mali0'),
          (b'chown system graphics /dev/mali0',b'chown graphics shader_cache /dev/mali0')],0o500)]:
        data=(src/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError(f'unknown input {name}')
        for old,new in edits:
            if data.count(old)!=1:
                raise ValueError(name)
            data=data.replace(old,new)
        path=dst/name
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as output:
            output.write(data)
        path.chmod(mode)

if __name__=='__main__':
    apply(Path(sys.argv[1]),Path(sys.argv[2]))
