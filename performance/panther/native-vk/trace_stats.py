"""Summarize completed RS spans from the text output of hitrace."""
import collections
import math
from pathlib import Path
import re
import statistics
import sys

MARK = re.compile(r'-(\d+)\s+.*? (\d+\.\d+): tracing_mark_write: ([BE])\|(\d+)\|(.*)')
SPANS = {
    "screen_wait": "PantherVK screen buffer release wait",
    "unavailable": "PantherVK screen release unavailable",
    "gpu": "PantherVK::Submit",
    "cleanup": "Clear memory cache, cause the moment",
    "render": "RenderFrame|",
    "wait": "PostAndWait, parallel type",
    "capture": "RSSurfaceCaptureTaskParallel::TakeSurfaceCapture, NodeId:",
    "allocation": "PantherVK capture allocation",
    "capture_submit": "PantherVK capture submit",
    "fence_wait": "PantherVK capture fence wait",
    "readback": "PantherVK capture readback",
    "completion": "PantherVK capture completion",
    "recent": "Panther local recents",
    "serialize": "Panther serialize",
    "worker": "Panther worker kind=",
}


def measure(path):
    stacks = collections.defaultdict(list)
    durations = collections.defaultdict(list)
    with path.open(errors="replace") as lines:
        for line in lines:
            match = MARK.search(line)
            if not match:
                continue
            tid, timestamp, kind, pid, label = match.groups()
            stack = stacks[pid, tid]
            if kind == "B":
                stack.append((float(timestamp), label))
            elif stack:
                begin, label = stack.pop()
                for key, needle in SPANS.items():
                    if needle in label:
                        durations[key].append((float(timestamp) - begin) * 1000)
                        break
    if not durations["render"]:
        raise ValueError(f"No completed render frames in {path}")
    return durations


if __name__ == "__main__":
    print("trace span count median_ms p95_ms max_ms above_400ms")
    for filename in sys.argv[1:]:
        for name, data in sorted(measure(Path(filename)).items()):
            xs = sorted(data)
            print(filename, name, len(xs), f"{statistics.median(xs):.2f}",
                  f"{xs[math.ceil(.95 * len(xs)) - 1]:.2f}", f"{xs[-1]:.2f}",
                  sum(x > 400 for x in xs))
