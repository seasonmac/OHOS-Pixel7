"""Verify stock CP2A touch providers against the OHOS kernel before device testing."""
import argparse
import io
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
from lwis_check import exports
from phone162 import READER, SHA, digest, require, versions

MODULES = {
    'goog_touch_interface.ko': '203b9e6f21c3d4494047d88a5fbf1ce64c085e9de4d643ffc1aac84982f6f42f',
    'fps_touch_handler.ko': '89aade10b1993a93eab3c38f41a3e2fade5b3b314ae5a75d2594acf0e22fdb06',
}


def check(source, init_boot, symvers):
    require(digest(init_boot) == '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1', 'init_boot')
    require(digest(symvers) == 'ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312', 'kernel')
    symbols = {x[1]: int(x[0], 16) for x in map(str.split, symvers.read_text().splitlines())}
    for _, data in READER['firmware'](init_boot):
        symbols.update(exports(data))
    verified = {}
    with ZipFile(source) as z:
        for name, expected in MODULES.items():
            require(z.getinfo(name).file_size < 2**20, name)
            data = z.read(name)
            require(SHA(data).hexdigest() == expected, name)
            imports = versions(data)
            require(imports and imports.items() <= symbols.items(), name+' incompatible symbols')
            print(name, len(imports), 'imports verified')
            symbols.update(exports(data))
            verified[name] = data
    return verified


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('modules', help='zip containing the two CP2A modules, or - for stdin')
    parser.add_argument('init_boot', type=Path)
    parser.add_argument('symvers', type=Path)
    parser.add_argument('--dest', type=Path, help='optional new private output directory')
    args = parser.parse_args()
    source = io.BytesIO(sys.stdin.buffer.read(2**22)) if args.modules == '-' else args.modules
    pair = check(source, args.init_boot, args.symvers)
    if args.dest:
        args.dest.mkdir(mode=0o700)
        for name, module in pair.items():
            (args.dest/name).write_bytes(module)
