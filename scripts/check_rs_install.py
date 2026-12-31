"""Verify a saved panther P0 -> RS incremental installation, without device access."""
import argparse
from pathlib import Path
import uuid

from check_p0_flash import compare, hashes
from rs_incremental import RS, BEFORE, AFTER, BASE, require_hash


def modules(folder):
    rows = (folder/'modules').read_text().splitlines()
    names = {line.split()[0] for line in rows}
    if len(names) != 130 or len(rows) != 130:
        raise ValueError('Expected 130 unique modules')
    return names


def check(before, after, images):
    ids = [uuid.UUID((path/'boot-id').read_text().strip()) for path in (before, after)]
    if ids[0] == ids[1]:
        raise ValueError('No reboot')
    original = hashes(before/'live.sha256')
    if len(original) != 4994 or original.get(RS) != BEFORE:
        raise ValueError('Unexpected P0 files')
    original[RS] = AFTER
    compare(original, hashes(after/'live.sha256'), 'Live files')
    if modules(before) != modules(after):
        raise ValueError('Module set changed')
    manifest = hashes(images/'SHA256SUMS')
    require_hash(images/'system.img', manifest['system.img'])
    compare({
        'boot_a': '028a7d11a4057c71347ed9d3e942442d115cb9a57f8185ed426b6acf9a402eed',
        'vbmeta_a': 'c8b9b88053e6b3ea80d18bc2ac5b4f2f488f7c63afdbaafebbdc6a7a1caa27e8',
        'vendor_a': BASE['vendor.img'],
        'system_a': manifest['system.img'],
    }, hashes(after/'partitions'), 'Partitions')
    print('Reboot, service update and 130 modules verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ['before', 'after', 'images']:
        parser.add_argument(field, type=Path)
    check(**vars(parser.parse_args()))
