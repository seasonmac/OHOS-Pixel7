"""Verify private factory drivers against the kernel and the boot PMU provider."""
from pathlib import Path
import sys

from lwis_check import exports
from phone162 import READER, SHA, digest, require, versions

MODULES = {
    'st21nfc.ko': 'a8c5af6070d3cb9e0801e1f1c6d6de025e893d5e2c5093a16e74fa77ab54a521',
    'bcm47765.ko': 'ff72fb9a8aca77028f693854b0df4cdaa48f15790050678daced84fae1aa6aa2',
    'goodixfp.ko': '45c29e006e1199b0876fde076579593a4ed8368adcbb7f7532cb51a26bfc991a',
}


def check(factory, init_boot, symvers, dest):
    require(digest(factory) == 'afd9f50c66d201a2751de2b93b471d9188196c191d571293aa5274d94ece0312', 'factory')
    require(digest(init_boot) == '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1', 'init_boot')
    require(digest(symvers) == 'ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312', 'kernel')
    symbols = {x[1]: int(x[0], 16) for x in map(str.split, symvers.read_text().splitlines())}
    early = dict(READER['firmware'](init_boot))
    symbols.update(exports(early['exynos-pmu-if.ko']))
    drivers = dict(READER['firmware'](factory))
    for name, expected in MODULES.items():
        data = drivers[name]
        require(SHA(data).hexdigest() == expected, name)
        imports = versions(data)
        require(imports and imports.items() <= symbols.items(), name+' incompatible symbols')
        print(name, len(imports), 'imports verified')
    dest.mkdir(parents=True)
    for name in MODULES:
        (dest/name).write_bytes(drivers[name])


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
