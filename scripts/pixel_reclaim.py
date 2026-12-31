"""Adapt the pinned, unsigned Pixel stats module to the deployed vendor task layout."""
import hashlib
import struct

SCHED = 'f4797a9110558759df36f59ba6d7cfd3d338cbdd141a9efe46677bfb5088ba88'
STATS = '1154028ffdea2e09456e4fa3dc7e96e4a07a39878caf07227e1a0495f15a9d1c'
# Verified against BTF for panther-ohos61 and Google's matching vh/include/sched.h.
VENDOR = 0xbd8
STAMP = VENDOR + 8
NODE = VENDOR + 16
# .text relative sites of vh_direct_reclaim_begin and vh_direct_reclaim_end.
SITES = ((0x1654, 0xf905f528), (0x167c, 0xf945f508))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sections(data):
    check(data[:6] == b'\x7fELF\x02\x01' and data[18:20] == b'\xb7\x00', 'expected AArch64')
    start, = struct.unpack_from('<Q', data, 40)
    size, count, index = struct.unpack_from('<HHH', data, 58)
    def bounds(i):
        return struct.unpack_from('<QQ', data, start+i*size+24)
    names, length = bounds(index)
    table = bytes(data[names:names+length])
    return {table[struct.unpack_from('<I', data, start+i*size)[0]:].split(b'\0', 1)[0]:
            bounds(i) for i in range(count)}


def offsets(module):
    text, _ = sections(module)[b'.text']
    result = []
    for site, original in SITES:
        word, = struct.unpack_from('<I', module, text+site)
        check((word ^ original) & ~(0xfff << 10) == 0, 'unexpected reclaim instruction')
        result.append(((word >> 10) & 0xfff)*8)
    return tuple(result)


def verify_layout(sched, stats):
    check(hashlib.sha256(sched).hexdigest() == SCHED, 'unknown vh_sched layout')
    text, _ = sections(sched)[b'.text']
    node, = struct.unpack_from('<I', sched, text+0x924)
    check(node == (0x910002b6 | NODE << 10), 'unexpected dequeue node')
    check(offsets(stats) == (STAMP, STAMP) and STAMP + 8 <= NODE,
          'unsafe direct reclaim timestamp offset')


def adapt(sched, stats):
    check(hashlib.sha256(stats).hexdigest() == STATS, 'unknown pixel_stat_mm build')
    check(not stats.endswith(b'~Module signature appended~\n'), 'signed module')
    check(offsets(stats) == (NODE, NODE), 'unexpected input layout')
    sec = sections(stats)
    text, _ = sec[b'.text']
    fixed = bytearray(stats)
    for site, word in SITES:
        # Only the scaled immediate changes. Retain the original callbacks and exports.
        new_word = (word & ~(0xfff << 10)) | ((STAMP // 8) << 10)
        struct.pack_into('<I', fixed, text+site, new_word)
    note, size = sec[b'.note.gnu.build-id']
    check(size == 36 and fixed[note+12:note+16] == b'GNU\0', 'unexpected build ID')
    fixed[note+16:note+36] = hashlib.sha256(fixed).digest()[:20]
    verify_layout(sched, fixed)
    return bytes(fixed)


def ramdisk(reader, data):
    modules = dict(reader['modules'](data))
    stats = modules['pixel_stat_mm.ko']
    check(data.count(stats) == 1, 'ambiguous stats module')
    fixed = adapt(modules['vh_sched.ko'], stats)
    check(len(stats) == len(fixed), 'cpio member size')
    return data.replace(stats, fixed, 1)
