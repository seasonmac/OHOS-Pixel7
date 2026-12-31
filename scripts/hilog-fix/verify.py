"""Check a Panther power-shell test transcript and its concurrent hilog capture."""
import argparse
from collections import Counter
from pathlib import Path
import re

FAILURES = {
    "backlight": r"SetDisplayBacklight fail|panther brightness|invalid brightness|DrmConnector::SetBrightness .*error",
    "commit": r"drmModeAtomicCommit failed|apply plane failed|can not set dpms|post composition apply failed",
    "composer": r"Composer v1.5 registration timed out|IDisplayComposerInterface::Get return nullptr",
    "watchdog": r"hungtask|hguard/user_list",
    "qos": r"open qos node failed|Failed to set thread QoS",
    "kbox": r"/sys/kbox/snapshot_clear",
}


def check(transcript, hilog):
    levels = re.findall(r"Override brightness to (\d+)\s+(\d+)\s+(\d+)", transcript)
    if [x[0] for x in levels] != ["48", "160", "96"] or "Restore brightness" not in transcript:
        raise ValueError("Expected three overrides followed by restore")
    by_level = sorted((int(level), int(raw), int(actual)) for level, raw, actual in levels)
    last = 0
    for level, raw, actual in by_level:
        if raw != actual or not last < raw <= 4095:
            raise ValueError(f"Unexpected backlight at {level}: {raw}, {actual}")
        last = raw
    if re.findall(r"Current State: (\w+)", transcript) != ["SLEEP", "AWAKE"] * 3:
        raise ValueError("Expected three sleep/wake transitions")
    pairs = re.findall(r"^([0-9]+) +([0-9]+) *$", transcript, re.M)
    if len(pairs) != 3 or len(set(pairs)) != 1 or pairs[0][0] == pairs[0][1]:
        raise ValueError("Missing or changing display PIDs")
    counts = Counter()
    for line in hilog.splitlines():
        fields = line.split(None, 6)
        if len(fields) < 7 or fields[4] not in ("E", "F"):
            continue
        counts["errors"] += 1
        for label, pattern in FAILURES.items():
            if re.search(pattern, fields[6], re.I):
                counts[label] += 1
    if not counts["errors"]:
        raise ValueError("No parsed errors, check input format and capture")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("hilog", type=Path)
    args = parser.parse_args()
    result = check(args.transcript.read_text(), args.hilog.read_text(errors="replace"))
    for label in FAILURES:
        print(label, result[label])
    raise SystemExit(int(any(result[label] for label in FAILURES)))
