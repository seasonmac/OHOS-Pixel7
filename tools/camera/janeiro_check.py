"""Offline CP2A Janeiro compatibility gate for the current 6.1.162 boot."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from phone162 import READER, SHA, digest, require, tool, versions
from lwis_check import exports

DRIVER = '00d8df14f3b2f516fdf572b0b3ed956dd3e18dd166b66cae134d2d443e3d90a0'
FIRMWARE = '52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3'
EXPORTERS = {
    'gsa.ko': '72cca90ba2914c0cf2eef21178bc230ceb6941a7729a6c2e9726ce637e180853',
    'gs_thermal.ko': 'da55324aa4c0ef5807ebc60aed08d0317ac82f6351649da2d7fef61b5f5d9c39',
    'cmupmucal.ko': '7934c27cebaa826b787dd6059ca4960c1fd95ce5ecfaaa9fcf38922dfb31b2db',
    'exynos_pm_qos.ko': '5aa3fa7061ca0c283bd3e9dc209e07ea22896c3a04725932e6c7cab75b0e6089',
    'bts.ko': 'cdd4fa2b21e999fd085feee83baccb062ffd74d5cbed3f37fdb795bbce2e437e',
    'google_bcl.ko': 'e8424f19f91f7235b66f05e34cb24d63e8b7b6f0b450a84cb517b8fdbd439601',
}


def verify(inputs, images, symvers):
    require(digest(inputs/'janeiro.ko') == DRIVER, 'wrong Janeiro driver')
    require(digest(inputs/'edgetpu-janeiro.fw') == FIRMWARE, 'wrong Janeiro firmware')
    require(digest(symvers) == 'ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312',
            'kernel symbols')
    boot = images/'init_boot.img'
    require(digest(boot) == '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1',
            'init_boot')
    modules = dict(READER['modules'](READER['ramdisk'](boot)))
    symbols = {x[1]: int(x[0], 16) for x in map(str.split, symvers.read_text().splitlines())}
    for name, expected in EXPORTERS.items():
        data = modules.get(name) or tool('debugfs', '-R', 'cat /modules/'+name, images/'vendor.img')
        require(SHA(data).hexdigest() == expected, name)
        symbols.update(exports(data))
    required = versions((inputs/'janeiro.ko').read_bytes())
    require(len(required) == 261 and required.items() <= symbols.items(), 'Janeiro CRC mismatch')
    return symbols


if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
    print('Janeiro CP2A imports=261 verified=261')
