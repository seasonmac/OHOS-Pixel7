"""Offline only. Add the session-state candidate to broker12 or wake-pair23."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'hdi'))
from broker_super import BASE
from system_library_trial import LibraryTrial

BASELINE = {**BASE,
            'vendor.img': '8d40f343813df1b430c7785429dc19116110d9f33ec2db9371d94dd493bdbafe',
            'super.img': '91bb7d90105f65c17ac84fa5828d67eb3b48e8065680564a0987e24d4a7baeff'}
PATH = '/system/lib64/liblbsservice_gnss.z.so'
STOCK = '9511eb00aec0d67dc9b216bc6131db7d0f883fe98761a87904b814fb423ec3a0'
CANDIDATE = '888c26fb603ab94e43ae2be2f43474185d2595be8a9333c898fd4880731deae4'


trial = LibraryTrial('gnss-broker-super12', BASELINE, PATH, STOCK, CANDIDATE)
recovery = LibraryTrial('wake-pair23/candidate', {
    **BASELINE,
    'system.img': 'abf4fdf5cbde69423aa70e7a1f7689c5351f0848fa7699382363417dca8a3f0a',
    'vendor.img': '859292c4988c5f76e346be1a37254d590245367897591e3147e6a3d142d12598',
    'super.img': '9a8770aa6c4498a229faeb7fe2af9d404017bbe027460675eb9733a03ea76fe2',
}, PATH, STOCK, '1c4cee4cc32ae6cb7c4671bb27c2800b6a82bc35b0c615850515e4e677546702')
compare = trial.compare
build = trial.build


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('current', 'lp', 'library', 'dest'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--recover-stop', action='store_true', help='use wake-pair23 and both patches')
    args = parser.parse_args()
    selected = recovery if args.recover_stop else trial
    selected.build(args.current, args.lp, args.library, args.dest)
