"""Use the stock CSF small-page path for aligned, non-protected firmware sections."""
import hashlib
import struct

from pixel_reclaim import sections, check

ORIGINAL = '25c2a85ae9576222c57db0ff19484134915b1c5c3feb870ad30d667e729ea64a'
FIXED = '1d4d1aaf1155cb3419aa9f9c9b4ac8cf52d2cf2702394a9f0600fa738170c1f0'
SITE = 0x9f614
SMALL = 0x9f838


def adapt(module):
    check(hashlib.sha256(module).hexdigest() == ORIGINAL, 'unknown panther mali_kbase')
    check(not module.endswith(b'~Module signature appended~\n'), 'signed Mali module')
    text, size = sections(module)[b'.text']
    check(size > SMALL + 8, 'CSF loader truncated')
    # kbase_csf_firmware_load_init: protected entries have already branched
    # away. w3 holds the actual number of 4K pages, w15 the GPU VA.
    check(struct.unpack_from('<4I', module, text + SITE - 12) ==
          (0x37283364, 0x530c7c43, 0x720051ff, 0x54000e20), 'unexpected CSF alignment test')
    # The existing small-page path sets is_small_page and keeps num_pages.
    check(struct.unpack_from('<2I', module, text + SMALL) ==
          (0x5280003c, 0x2a0303fb), 'unexpected CSF page selection')
    fixed = bytearray(module)
    struct.pack_into('<I', fixed, text + SITE, 0x54000000 | (((SMALL - SITE) // 4) << 5))
    check(hashlib.sha256(fixed).hexdigest() == FIXED, 'CSF module digest')
    return bytes(fixed)
