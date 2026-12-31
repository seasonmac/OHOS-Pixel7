"""Check CP2A GXP imports against the target kernel and its exact Janeiro dependency."""
from pathlib import Path
import sys

from janeiro_check import verify
from phone162 import digest, require, versions
from lwis_check import exports

FILES = {
    'gxp.ko': '2c458465633861943b235105b615062e005dd1c83ee1b926672ea626b42e8328',
    'gxp_fw_core0': '2265b1026a2d8528bed8b8a7b8f4b1a0bc51b470ad72fcb7920e6b26c20b54a7',
    'gxp_fw_core1': '6b4e0f364cf7e621e4f57ea70a3d1b06abb14a5e9690f4d0e67447922175a16e',
    'gxp_fw_core2': '57b7422f50054d4a9d9bccfadf3f45dc4872115b36d7a1bf63f41e388c272542',
    'gxp_fw_core3': 'cdb5a64e567feb8e0c621a187239c3f3f5009fdcbbd256c01627c98d6ac6523e',
}


def check(root, images, symvers):
    symbols = verify(root/'janeiro', images, symvers)
    for name, expected in FILES.items():
        require(digest(root/'gxp'/name) == expected, name)
    symbols.update(exports((root/'janeiro/janeiro.ko').read_bytes()))
    imports = versions((root/'gxp/gxp.ko').read_bytes())
    require(len(imports) == 295 and imports.items() <= symbols.items(), 'GXP CRC mismatch')


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
    print('GXP CP2A imports=295 verified=295')
