"""Generate a diagnostic-only history miss for the isolated panther build."""
from pathlib import Path
import sys

if __package__:
    from .delayed import delayed
else:
    from delayed import delayed


INJECT = """    // Diagnostic only. Never modify a saved network or the available channel list.
    std::vector<int32_t> allowed;
    if (!WifiChannelHelper::GetInstance().GetAvailableScanFreqs(
        ScanBandType::SCAN_BAND_BOTH_WITH_DFS, allowed)) {
        return false;
    }
    const auto &saved = config.scanFreqs;
    auto alternate = std::find_if(allowed.cbegin(), allowed.cend(), [&saved](int32_t f) {
        return f >= 2422 && f <= 2452 &&
            std::find(saved.cbegin(), saved.cend(), f) == saved.cend();
    });
    if (alternate == allowed.cend()) {
        return false;
    }
    config.scanFreqs.assign(1, *alternate);
"""


def miss(patch):
    base = delayed(patch)
    marker = '+    config.scanType = ScanType::SCAN_TYPE_SYSTEMTIMER;'
    n = len(INJECT.splitlines())
    edits = [(marker, ''.join('+'+line+'\n' for line in INJECT.splitlines())+marker),
             ('Panther history scan queued', 'Panther diagnostic nonhistory scan queued'),
             ('@@ -1581,7 +1581,50 @@', f'@@ -1581,7 +1581,{50+n} @@'),
             ('@@ -1612,6 +1655,10 @@', f'@@ -1612,6 +{1655+n},10 @@')]
    for old, new in edits:
        if base.count(old) != 1:
            raise ValueError('unexpected scan patch')
        base = base.replace(old, new)
    return base


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[3]/'patches/0077-panther-wifi-history.patch'
    with Path(sys.argv[1]).open('x') as out:
        out.write(miss(source.read_text()))
