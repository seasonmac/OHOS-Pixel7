"""Check the full diff against the image's appspawn configuration."""
from pathlib import Path
import json
import sys
import tempfile
from build import configure

base = Path(sys.argv[1])
expected = json.loads(base.read_bytes())
source = '/system/lib64/compat/sohu/libcurl_shared_http3.z.so'
for curl in (source, '/data/cover-test.XXXXXXXX/mx.so'):
    actual = json.loads(configure(base, curl))
    rule, = actual['individual'][0].pop('com.sohu.sohuvideoharmony')
    assert actual == expected
    assert set(rule) == {'sandbox-switch', 'appIdentifier', 'mount-paths'}
    assert rule['appIdentifier'] == '5765880207854032339'
    assert rule['sandbox-switch'] == 'ON'
    paths = rule['mount-paths']
    assert len(paths) == 2
    assert [(p['src-path'], p['sandbox-path']) for p in paths] == [
        (curl, '/system/lib64/platformsdk/libcurl_shared_http3.z.so'),
        (str(Path(curl).parent / 'libhttp.z.so'), '/system/lib64/module/net/libhttp.z.so'),
    ]
    assert all(p['sandbox-flags'] == ['bind'] and p['check-action-status'] == 'true'
               for p in paths)
with tempfile.TemporaryDirectory() as tmp:
    other = Path(tmp) / 'other.json'
    other.write_text('{}')
    try:
        configure(other, source)
    except ValueError:
        pass
    else:
        raise AssertionError('unexpected baseline was accepted')
print('verified app identity, two private files, no other policy changes, baseline guard')
