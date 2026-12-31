"""Build covers for the pinned Pixel 7 video image without changing GN inputs."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys

BUNDLE = 'com.sohu.sohuvideoharmony'
IDENTIFIER = '5765880207854032339'
CURL = '/system/lib64/platformsdk/libcurl_shared_http3.z.so'
SANDBOX = '979a9e1ff3d01af7efcb3454ffc4d270b7f086792cbb9cbe5c5a8a68f89fcf64'
MATCHED = '28ad88f136d39f25ba602767e2fe6324890f89d69a93f645386ee921e5c71b2b'
SOURCE = '/system/lib64/compat/sohu/libcurl_shared_http3.z.so'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def configure(base, source):
    if digest(base) != SANDBOX:
        raise ValueError('unexpected sandbox baseline')
    http = str(Path(source).parent / 'libhttp.z.so')
    config = json.loads(base.read_bytes())
    individual, = config['individual']
    if BUNDLE in individual:
        raise ValueError('existing bundle policy')
    individual[BUNDLE] = [{
        'sandbox-switch': 'ON',
        'appIdentifier': IDENTIFIER,
        'mount-paths': [{
            'src-path': source,
            'sandbox-path': CURL,
            'sandbox-flags': ['bind'],
            'check-action-status': 'true',
        }, {
            'src-path': http,
            'sandbox-path': '/system/lib64/module/net/libhttp.z.so',
            'sandbox-flags': ['bind'],
            'check-action-status': 'true',
        }],
    }]
    return json.dumps(config, indent=2, ensure_ascii=False) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('product', type=Path, help='out/panther')
    parser.add_argument('out', type=Path)
    parser.add_argument('--test-dir', type=Path)
    parser.add_argument('--curl', type=Path, required=True)
    args = parser.parse_args()
    if digest(args.curl) != MATCHED:
        parser.error('expected the matching Mate X6 RCP transport')
    source = SOURCE
    if args.test_dir:
        if not re.fullmatch(r'/data/cover-test\.[A-Za-z0-9]{8}', str(args.test_dir)):
            parser.error('expected a private device test directory')
        source = str(args.test_dir / 'mx.so')
    sandbox = configure(args.product / 'packages/phone/system/etc/sandbox/appdata-sandbox.json', source)
    out = args.out.resolve()
    out.mkdir()
    subprocess.run([sys.executable, Path(__file__).with_name('relink_http.py'), args.product, out], check=True)
    es = args.product.resolve() / 'clang_x64/arkcompiler/ets_frontend/es2abc'
    subprocess.run([es, '--module', '--extension', 'js', '--target-api-version', '23',
                    '--output', out / 'rcp.abc', 'rcp.js'], check=True, cwd=Path(__file__).resolve().parent)
    (out / 'appdata-sandbox.json').write_text(sandbox)
    for path in (out / 'rcp.abc', out / 'appdata-sandbox.json', out / 'candidate/libhttp.z.so'):
        print(digest(path), path.relative_to(out))


if __name__ == '__main__':
    main()
