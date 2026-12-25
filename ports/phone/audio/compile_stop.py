"""Rebuild and verify the panther audio client from a trusted product tree using SDK 23."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from relink import link_client, verify

SERVICE = 'foundation/multimedia/audio_framework/services/audio_service'
SOURCE = Path(SERVICE)/'client/src/renderer_in_client_public.cpp'
BASE = '342a0f4006d08190ccf3816cd187591fb5bd89cead743da5d5bd7ab8f896431c'


LIB = 'libaudio_stream_client.z.so'


def build(root, dest, sdk):
    root, dest, sdk = (p.resolve() for p in (root, dest, sdk))
    product = root/'out/panther'
    spec = (product/'obj'/SERVICE/'audio_stream_client.ninja').read_text()
    if hashlib.sha256(spec.encode()).hexdigest() != 'd61e8a3b2ce5d7091080e8772eb3fe05b8d34240c08ad52f5212def8fa192300':
        raise ValueError('unexpected GN target')
    src = (root/SOURCE).read_bytes()
    if hashlib.sha256(src).hexdigest() != BASE:
        raise ValueError('unexpected client baseline')
    dest.mkdir()
    candidate = dest/SOURCE
    candidate.parent.mkdir(parents=True)
    candidate.write_bytes(src)
    subprocess.run(['patch','-p1','-F0'], input=(Path(__file__).resolve().parents[3]/'patches/0080-audio-paused-stop.patch').read_bytes(),
                   cwd=dest/'foundation/multimedia/audio_framework', check=True)
    baseline = product/'multimedia/audio_framework'/LIB
    if hashlib.sha256(baseline.read_bytes()).hexdigest() != '302a9f69ce5361ed3fdae1801ee78857746c3fe35d0ec8bdd9da9f69395737bd':
        raise ValueError('unexpected audio client')
    link_client(product, dest, sdk, spec, candidate, SOURCE, baseline)
    verify(baseline, dest, sdk)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tree', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    args = parser.parse_args()
    build(args.tree, args.dest, args.sdk)
