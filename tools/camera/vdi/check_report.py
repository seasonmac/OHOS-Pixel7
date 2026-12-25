"""Negative checks against a genuine frame log. No device access."""
from pathlib import Path
import sys
from manifest import generate


def test_report(log):
    profile = generate(log)
    if profile.count('    {') != 2 or 'timestamp_ns' in profile or log.splitlines()[0] in profile:
        raise AssertionError('unexpected profile contents')
    for original, broken in (
        ('hwl frame id=0 count=1', 'hwl frame id=0 count=0'),
        ('hwl frame id=1 count=1', 'hwl frame id=1 count=0'),
        ('hwl output id=1 format=35 size=640x480', 'hwl output id=1 format=35 size=640x481'),
        ('hwl property ro.product.device=panther', 'hwl property ro.product.device=unknown'),
        ('hwl path open errno=0 /dev/lwis-sensor-nagual', 'hwl path open errno=2 /dev/lwis-sensor-nagual'),
        ('orientation=90 active=0,0,4080,3072', 'orientation=270 active=0,0,4080,3072'),
        ('active=0,0,3440,2448', 'active=0,0,3440,2460'),
        ('hwl exit=0', 'hwl exit=1'),
    ):
        if original not in log:
            raise AssertionError(original)
        try:
            generate(log.replace(original, broken))
        except ValueError:
            continue
        raise AssertionError('accepted corrupted evidence: ' + broken)
    print('Validated a dual-camera profile and rejected eight corrupted reports')


if __name__ == '__main__':
    test_report(Path(sys.argv[1]).read_text())
