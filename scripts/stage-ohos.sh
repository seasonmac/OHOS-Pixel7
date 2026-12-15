#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 || "$1" != --source ]]; then
  printf 'Usage: %s --source <isolated OpenHarmony tree>\n' "$0" >&2
  exit 2
fi

port_root="$(cd "$(dirname "$0")/.." && pwd -P)"
source_dir="$(cd "$2" && pwd -P)"
if [[ "$source_dir" != "$port_root/.build/"* || -L "$source_dir/.repo" || ! -d "$source_dir/.repo" || ! -f "$source_dir/build.sh" ]]; then
  printf 'Use an isolated OpenHarmony tree under %s/.build\n' "$port_root" >&2
  exit 2
fi

exec 9> "$source_dir/.repo/ohos7-stage.lock"
flock -n 9 || { printf 'Staging is already running for %s\n' "$source_dir" >&2; exit 1; }

python3 - "$port_root" "$source_dir" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

import os
root, destination = map(Path, sys.argv[1:])
overlay = root / "overlay"
state_file = destination / ".repo/ohos7-overlay.json"
previous = json.loads(state_file.read_text()) if state_file.exists() else {}

files = {path.relative_to(overlay).as_posix(): path
         for path in sorted(overlay.rglob("*")) if path.is_file()}
files.update({p.relative_to(root).as_posix(): p
              for p in (root / "device").rglob("*") if p.is_file()})
if (root / "baselines/modules.sha256").exists():
    inputs = root / ".build/inputs"
    modules = Path(os.environ.get("PANTHER_MODULES", inputs / "modules"))
    for line in (root / "baselines/modules.sha256").read_text().splitlines():
        expected, name = line.split()
        module = modules / name
        if not module.is_file() or hashlib.sha256(module.read_bytes()).hexdigest() != expected:
            sys.exit(f"Missing or mismatched module: {module}")
        files[f"device/board/google/panther/modules/{name}"] = module
    lib = Path(os.environ.get("LIBTINFO5", inputs / "libtinfo.so.5"))
    files["prebuilts/mingw-w64/ohos/linux-x86_64/clang-mingw/lib/libtinfo.so.5"] = lib.resolve()
if not files:
    sys.exit(f"No overlay files in {overlay}")
if set(previous) - files.keys():
    sys.exit("Overlay files were removed. Use a fresh isolated tree.")

new_state = {}
updates = []
for name, source in files.items():
    target = destination / name
    if source.is_symlink() or target.resolve() != target:
        sys.exit(f"Refusing to follow a symlink while staging {name}")
    contents = source.read_bytes()
    digest = hashlib.sha256(contents).hexdigest()
    new_state[name] = digest
    if target.exists():
        if not target.is_file():
            sys.exit(f"Conflicting destination: {target}")
        target_digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if target_digest == digest:
            continue
        if target_digest != previous.get(name):
            sys.exit(f"Local changes would be overwritten: {target}")
    updates.append((target, contents))

for target, contents in updates:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(contents)

new_state_file = state_file.with_suffix(".tmp")
new_state_file.write_text(json.dumps(new_state, indent=2) + "\n")
new_state_file.replace(state_file)
print(f"Staged {len(updates)} of {len(files)} panther overlay files")
PY
