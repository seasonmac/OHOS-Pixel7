"""Offline only. Add the session-state candidate to the verified broker12 image."""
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
compare = trial.compare
build = trial.build


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('current', 'lp', 'library', 'dest'):
        parser.add_argument(arg, type=Path)
    build(**vars(parser.parse_args()))
