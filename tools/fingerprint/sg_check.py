"""Extract and check the local 6.1.162 SCSI generic module. Never load a driver."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
from phone162 import READER, SHA, digest, require, versions

BOOT = 'afd9f50c66d201a2751de2b93b471d9188196c191d571293aa5274d94ece0312'
KERNEL = 'ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312'
SG = '33fda25af2e034fc876be1e2277d8f3b6177dd81634f13c49636b2f8eccf1ddc'


def verify(boot, symvers):
    require(digest(boot) == BOOT, 'unexpected vendor_kernel_boot')
    require(digest(symvers) == KERNEL, 'unexpected Module.symvers')
    data, = [module for name, module in READER['firmware'](boot) if name == 'sg.ko']
    require(SHA(data).hexdigest() == SG, 'unexpected sg.ko')
    imports = versions(data)
    symbols = {x[1]: int(x[0], 16) for x in map(str.split, symvers.read_text().splitlines())}
    require(len(imports) == 95 and imports.items() <= symbols.items(), 'sg.ko CRC mismatch')
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('vendor_kernel_boot', 'symvers', 'output'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    blob = verify(args.vendor_kernel_boot, args.symvers)
    with args.output.open('xb') as f:
        f.write(blob)
    print(SG, 'sg.ko 95 imports verified')
