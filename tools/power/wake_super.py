"""Build the display wake candidate from gnss01 without applying GNSS trials."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'gnss/hdi'))
from broker_super import BASE
from system_library_trial import LibraryTrial

WAKE = LibraryTrial(
    'gnss01', BASE, '/system/lib64/libdms.z.so',
    'dbdfe1b992efc6bfee68583c6a91e051ff79166811b5a9ef5e5b0c327ba868be',
    'c4db87fc2781c0a9be1ab0da9fd3e61d0524f50be5fbafb6c0183ad10ecb2586')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('current', 'lp', 'library', 'dest'):
        parser.add_argument(arg, type=Path)
    WAKE.build(**vars(parser.parse_args()))
