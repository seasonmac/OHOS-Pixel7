"""Check all 24 on-device window cases, including storage and EGLImage interpretation."""
from pathlib import Path
import re
import sys

from verify_window import verify


def verify_formats(report):
    groups = re.split(r'^format=', report, flags=re.M)
    if len(groups) != 5 or groups[0].strip():
        raise ValueError("expected four format groups")
    total = 0
    for layout, group in zip(("RGBA", "RGBX", "BGRA", "BGRX"), groups[1:]):
        name, _, cases = group.partition("\n")
        if name != layout:
            raise ValueError("missing format " + layout)
        total += verify(cases)
        expected = 'ffff0000 ff00ff00' if name.endswith('X') else '55ff0000 aa00ff00'
        for case in cases.split("test=")[1:]:
            if re.findall(r'^layout=(.*)$', case, re.M) != [layout + " pitch=4352"]:
                raise ValueError("incorrect storage layout " + layout)
            if re.findall(r'^view=(.*)$', case, re.M) != [expected]:
                raise ValueError("incorrect EGLImage view " + layout)
    return total


if __name__ == "__main__":
    print("direct fenced frames", verify_formats(Path(sys.argv[1]).read_text()))
