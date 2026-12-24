"""Check GS201 camera modules against the panther kernel and the actual provider ELFs."""
from pathlib import Path
import struct
import sys

from phone162 import READER, SHA, digest, require, tool, versions

EXPECTED = {
    'init_boot.img': '105ecad5ca9c72cb80225cf47ce17e534c0fe772568a268b3de96e08a45571c1',
    'vendor.img': 'af340ec62253bbfaa6277f02e9f71b392bd369b0efa6a246b8386c6cd46d7cf3',
    'vendor_dlkm.img': '191786064281571597aa6402438b0385162c9ddc56f7bb12d12bfe5d05334e35',
}
MODULES = {
    's2mpg1x-gpio.ko': '081a1ba135e4a2a041ff6c917252520afe91268b2146b1743ac3d0c5fc7a01f8',
    'phy-exynos-mipi.ko': 'bc0c8f9c822d15d13c169827018f42181050a499522ceacf39d526198c472c6a',
    'pinctrl-slg51002.ko': 'c32f96a38d0277b029e8d904a3c1b43ad5c0d26b63df7912ff1d3d80bc739162',
    'slg51002-regulator.ko': 'a16bdea6ad29bdf714d1c075917cd4ea05ded22e7faba368898104683a32ff4e',
    'slg51002-core.ko': '1ec5c20906977617462e1ad1c758da55acfceb798757bb53d2c182cbaa1aa88a',
    'stmvl53l1.ko': 'f8a7777fd1aa87dab0c6e54d0b2c84de3b42ea8c10f27bdad5333554619d466d',
    'lwis.ko': '82ba03bfcef4a31aa2c13f2451f16962af79c784254cd856c02b952c985b7735',
}


def exports(data):
    require(data[:6] == b'\x7fELF\x02\x01', 'ELF64 LE')
    table, = struct.unpack_from('<Q', data, 40)
    size, count, names = struct.unpack_from('<HHH', data, 58)
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, table+i*size) for i in range(count)]

    def body(idx):
        start, length = sections[idx][4:6]
        return data[start:start+length]

    strings = body(names)
    for i, section in enumerate(sections):
        if section[1] != 2:  # SHT_SYMTAB
            continue
        symnames = body(section[6])
        for offset, _, _, idx, value, _ in struct.iter_unpack('<IBBHQQ', body(i)):
            name = symnames[offset:symnames.index(b'\0', offset)]
            if name.startswith(b'__crc_'):
                require(strings[sections[idx][0]:].startswith(b'__kcrctab'), 'unexpected CRC storage')
                yield name[6:].decode(), struct.unpack_from('<I', body(idx), value)[0]


def check(images, symvers, dest):
    for name, expected in EXPECTED.items():
        require(digest(images/name) == expected, name)
    require(digest(symvers) == 'ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312', 'kernel')
    symbols = {x[1]: int(x[0], 16) for x in map(str.split, symvers.read_text().splitlines())}
    early = dict(READER['modules'](READER['ramdisk'](images/'init_boot.img')))
    for name in ('s2mpg12-mfd.ko', 's2mpg13-mfd.ko', 'exynos-pmu-if.ko', 'slc_pt.ko', 'bts.ko', 'exynos_pm_qos.ko'):
        data = early.get(name) or tool('debugfs', '-R', 'cat /modules/'+name, images/'vendor.img')
        symbols.update(exports(data))
    root = '/lib/modules/6.1.124-android14-11/'
    image = images/'vendor_dlkm.img'
    deps = tool('debugfs', '-R', 'cat '+root+'modules.dep', image).decode().splitlines()
    pending = {}
    for name, expected in MODULES.items():
        path, = [s.split(':')[0] for s in deps if s.split(':')[0].endswith('/'+name)]
        data = tool('debugfs', '-R', 'cat '+root+path, image)
        require(SHA(data).hexdigest() == expected, name)
        imports = versions(data)
        require(imports, 'empty imports')
        for symbol, crc in imports.items():
            require(symbols.get(symbol) == crc, name+' unresolved or incompatible '+symbol)
        print(name, len(imports), 'imports verified')
        symbols.update(exports(data))
        pending[name] = data
    dest.mkdir(parents=True)
    for name, data in pending.items():
        (dest/name).write_bytes(data)


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
