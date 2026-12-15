#!/usr/bin/env bash
# T5-collect-fix2 mock harness (runs on server; tests codex/panther-collect script).
# Round 2 additions over round 1:
#  - shim speaks the NONCE sentinel protocol '<cmd>; echo "__RC_<nonce>_$?"'; it extracts
#    the per-call nonce from the wrapped command and echoes '__RC_<nonce>_<remote_rc>'.
#    <name>.rc = REMOTE command rc (sentinel); <name>.hdcrc = hdc transport rc (default 0).
#  - variant shims: hdc-nosent (suppress abilities sentinel), hdc-late (late fake after
#    sentinel), hdc-echo (C++ PTY command echo + ONLCR CRLF), hdc-race (uptime barrier).
#  - NEW gate cases: N1a/N1b (sentinel forgery), N2 (cross-build concurrency), R1 (prose
#    bypass), N3 (failover noise), R2 (PTY echo preamble), N4 (live-lock seize warning).
#  - R3: evidence STRUCTURE assertions are part of the rc gate (raw CR counts, commands.tsv
#    4 columns x 7 rows, failure scenes preserved, lock cleanup), not just informational.
# Portable repo root: derive from this script's location when it lives in
# <repo>/tests/collect-boot/, else fall back to the standard worktree path.
self_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$self_dir/../../scripts/collect-boot.sh" ]]; then
  REPO="${REPO:-$(cd "$self_dir/../.." && pwd)}"
else
  REPO="${REPO:-$HOME/github/pixel7-ohos-port/ohos7-probe-wt}"
fi
SCRIPT="$REPO/scripts/collect-boot.sh"
BASE="$REPO/out/collect-boot-verify"
UUID='3f2a9c1e-5b4d-4e8a-9c1f-0a2b3c4d5e6f'
rm -rf "$BASE"
mkdir -p "$BASE/bin" "$BASE/scenarios" "$BASE/cases" "$BASE/logs"
: > "$BASE/results.tsv"

# ---------- mock hdc shim (NONCE sentinel protocol) ----------
cat > "$BASE/bin/hdc" <<'SHIM'
#!/usr/bin/env bash
S="${MOCK_SCENARIO:?MOCK_SCENARIO not set}"
if [[ "${1:-}" == "list" && "${2:-}" == "targets" ]]; then
  printf 'list targets\n' >> "$S/hdc-calls.log"
  [[ -f "$S/targets.txt" ]] && cat "$S/targets.txt"
  rc=0; [[ -f "$S/list.rc" ]] && rc=$(cat "$S/list.rc")
  exit "$rc"
fi
if [[ "${1:-}" == "-t" ]]; then
  target="$2"; shift 2
  if [[ "${1:-}" != "shell" ]]; then echo "mock hdc: unsupported: $*" >&2; exit 64; fi
  shift
  cmd="$*"
  printf -- '-t %s shell %s\n' "$target" "$cmd" >> "$S/hdc-calls.log"
  base="$(printf '%s' "$cmd" | sed 's/; echo "__RC_.*$//')"
  nonce="$(printf '%s' "$cmd" | sed -n 's/.*; echo "__RC_\([0-9a-f]*\)_\$?"$/\1/p')"
  [[ -n "$nonce" ]] || { echo "mock hdc: cannot parse nonce from: $cmd" >&2; exit 64; }
  case "$base" in
    'readlink /proc/1/exe') n=pid1;;
    'param get const.ohos.fullname') n=version;;
    'cat /vendor/etc/ohos7-build-id') n=build_id;;
    'cat /proc/sys/kernel/random/boot_id') n=boot_id;;
    'cat /proc/mounts') n=mounts;;
    'hidumper -ls') n=abilities;;
    'cat /proc/uptime') n=uptime;;
    *) echo "mock hdc: unknown command: $base" >&2; exit 64;;
  esac
  if [[ -f "$S/enforce-target" ]] && ! tr -d '\r' < "$S/targets.txt" | grep -Fxq -- "$target"; then
    echo "[Fail]Target not found: $target" >&2; exit 1
  fi
  [[ -f "$S/$n.err" ]] && cat "$S/$n.err" >&2
  [[ -f "$S/$n.out" ]] && cat "$S/$n.out"
  rrc=0; [[ -f "$S/$n.rc" ]] && rrc=$(cat "$S/$n.rc")   # REMOTE command exit code
  printf '__RC_%s_%s\n' "$nonce" "$rrc"                 # nonce sentinel echoed by remote shell
  hrc=0; [[ -f "$S/$n.hdcrc" ]] && hrc=$(cat "$S/$n.hdcrc")  # hdc transport exit code
  exit "$hrc"
fi
echo "mock hdc: unsupported args: $*" >&2
exit 64
SHIM
chmod +x "$BASE/bin/hdc"

# ---------- variant shims (derived from the nonce shim) ----------
SHIM="$BASE/bin/hdc"
# nosent: suppress the real sentinel for abilities only (truncated/lost sentinel)
python3 - "$SHIM" "$BASE/bin/hdc-nosent" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read()
a = "  printf '__RC_%s_%s\\n' \"$nonce\" \"$rrc\""
assert a in t, "nosent anchor missing"
b = "  [[ \"$n\" != \"abilities\" ]] && printf '__RC_%s_%s\\n' \"$nonce\" \"$rrc\""
open(dst, "w").write(t.replace(a, b, 1))
PY
chmod +x "$BASE/bin/hdc-nosent"
# late: append a late fake token AFTER the real sentinel (abilities only)
python3 - "$SHIM" "$BASE/bin/hdc-late" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read()
a = "  printf '__RC_%s_%s\\n' \"$nonce\" \"$rrc\""
assert a in t, "late anchor missing"
b = a + "\n  [[ \"$n\" == \"abilities\" && -f \"$S/late.txt\" ]] && cat \"$S/late.txt\""
open(dst, "w").write(t.replace(a, b, 1))
PY
chmod +x "$BASE/bin/hdc-late"
# echo: simulate C++ PTY daemon (command echo preamble + ONLCR CRLF on every line)
python3 - "$SHIM" "$BASE/bin/hdc-echo" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read()
a = "  [[ -f \"$S/$n.err\" ]] && cat \"$S/$n.err\" >&2\n  [[ -f \"$S/$n.out\" ]] && cat \"$S/$n.out\""
b = "  [[ -f \"$S/$n.err\" ]] && cat \"$S/$n.err\" >&2\n  printf '%s\\r\\n' \"$cmd\"\n  [[ -f \"$S/$n.out\" ]] && sed 's/$/\\r/' \"$S/$n.out\""
assert a in t, "echo anchor missing"
t = t.replace(a, b, 1)
t = t.replace("printf '__RC_%s_%s\\n' \"$nonce\" \"$rrc\"", "printf '__RC_%s_%s\\r\\n' \"$nonce\" \"$rrc\"")
open(dst, "w").write(t)
PY
chmod +x "$BASE/bin/hdc-echo"
# race: barrier on the uptime call so two instances reach the dedup phase together
python3 - "$SHIM" "$BASE/bin/hdc-race" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read()
anchor = "  [[ -f \"$S/$n.err\" ]]"
barrier = """  if [[ "$base" == 'cat /proc/uptime' && -n "${RACE_DIR:-}" ]]; then
    touch "$RACE_DIR/arrived.$$"
    for _ in $(seq 100); do
      (( $(ls "$RACE_DIR" | grep -c '^arrived\\.') >= 2 )) && break
      sleep 0.05
    done
  fi
"""
assert anchor in t, "race anchor missing"
open(dst, "w").write(t.replace(anchor, barrier + anchor, 1))
PY
chmod +x "$BASE/bin/hdc-race"

# ---------- scenario builder ----------
make_good() { # $1 = scenario name
  local S="$BASE/scenarios/$1"
  mkdir -p "$S"
  printf 'ABC123\r\n' > "$S/targets.txt"
  printf '/init\n' > "$S/pid1.out"
  printf 'OpenHarmony-7.0.0.1\n' > "$S/version.out"
  printf 'B1\n' > "$S/build_id.out"
  printf '%s\n' "$UUID" > "$S/boot_id.out"
  printf '123.45 678.90\n' > "$S/uptime.out"
  cat > "$S/mounts.out" <<'M'
/dev/block/platform/soc/1da4000.ufs/by-name/system /system ext4 ro,seclabel 0 0
/dev/block/platform/soc/1da4000.ufs/by-name/vendor /vendor ext4 ro,seclabel 0 0
/dev/block/platform/soc/1da4000.ufs/by-name/userdata /data ext4 rw,seclabel 0 0
tmpfs /dev tmpfs rw,nosuid 0 0
M
  printf 'System abilities:\nAbilityManagerService\nRenderService\nWindowManagerService\n' > "$S/abilities.out"
}

# ---------- runner (per-case fake repo root) ----------
run_case() { # $1=name $2=scenario, rest=args
  local name="$1" scen="$2"; shift 2
  run_case_shim "$name" "$scen" "$BASE/bin/hdc" "$@"
}
run_case_shim() { # $1=name $2=scenario $3=shim, rest=args
  local name="$1" scen="$2" shim="$3"; shift 3
  local casedir="$BASE/cases/$name"
  mkdir -p "$casedir/scripts"
  cp "$SCRIPT" "$casedir/scripts/collect-boot.sh"
  rm -f "$BASE/scenarios/$scen/hdc-calls.log"
  local rc
  ( cd "$casedir" && \
    MOCK_SCENARIO="$BASE/scenarios/$scen" HDC_BIN="$shim" \
    bash "$casedir/scripts/collect-boot.sh" "$@" ) > "$BASE/logs/$name.log" 2>&1
  rc=$?
  cp "$BASE/scenarios/$scen/hdc-calls.log" "$BASE/logs/$name.calls.log" 2>/dev/null
  printf '%s\t%s\t%s\n' "$name" "$rc" "$*" >> "$BASE/results.tsv"
  printf 'CASE %-26s rc=%-3s args: %s\n' "$name" "$rc" "$*"
}
# run an EXISTING case's script from a DIFFERENT cwd (proves repo-root anchoring)
run_cross_cwd() { # $1=newname $2=source-case $3=scenario, rest=args
  local name="$1" src="$2" scen="$3"; shift 3
  mkdir -p "$BASE/cases/$name"
  rm -f "$BASE/scenarios/$scen/hdc-calls.log"
  local rc
  ( cd "$BASE/cases/$name" && \
    MOCK_SCENARIO="$BASE/scenarios/$scen" HDC_BIN="$BASE/bin/hdc" \
    bash "$BASE/cases/$src/scripts/collect-boot.sh" "$@" ) > "$BASE/logs/$name.log" 2>&1
  rc=$?
  printf '%s\t%s\t%s\n' "$name" "$rc" "$*" >> "$BASE/results.tsv"
  printf 'CASE %-26s rc=%-3s args: %s (cwd=%s, script=%s)\n' "$name" "$rc" "$*" "$name" "$src"
}

# ---------- scenarios ----------
make_good good
make_good no-device;      printf '[Empty]\r\n' > "$BASE/scenarios/no-device/targets.txt"
make_good multi;          printf 'ABC123\r\nDEF456\r\n' > "$BASE/scenarios/multi/targets.txt"
make_good cmdfail-hidumper;  : > "$BASE/scenarios/cmdfail-hidumper/abilities.out"; echo 1 > "$BASE/scenarios/cmdfail-hidumper/abilities.rc"
make_good cmdfail-param;     : > "$BASE/scenarios/cmdfail-param/version.out"; echo 1 > "$BASE/scenarios/cmdfail-param/version.rc"
make_good cmdfail-rc1-stdout; printf 'AbilityManagerService\n' > "$BASE/scenarios/cmdfail-rc1-stdout/abilities.out"; echo 1 > "$BASE/scenarios/cmdfail-rc1-stdout/abilities.rc"
make_good cmdfail-noise;     printf '[Fail]hidumper service not ready\n' > "$BASE/scenarios/cmdfail-noise/abilities.out"
make_good falsepass-probe;   printf 'hidumper: error: AbilityManagerService dump failed\n' > "$BASE/scenarios/falsepass-probe/abilities.out"
make_good bad-version;    printf 'OpenHarmony-6.1.0.0\n' > "$BASE/scenarios/bad-version/version.out"
make_good bad-build;      printf 'OTHER-BUILD\n' > "$BASE/scenarios/bad-build/build_id.out"
make_good empty-pid1;     : > "$BASE/scenarios/empty-pid1/pid1.out"
make_good bad-bootid;     printf 'not-a-uuid\n' > "$BASE/scenarios/bad-bootid/boot_id.out"
make_good missing-mount;  grep -v ' /data ' "$BASE/scenarios/good/mounts.out" > "$BASE/scenarios/missing-mount/mounts.out"
make_good list-fail;      : > "$BASE/scenarios/list-fail/targets.txt"; echo 1 > "$BASE/scenarios/list-fail/list.rc"
make_good cr-strip
for f in pid1 version build_id boot_id mounts abilities uptime; do
  sed 's/$/\r/' "$BASE/scenarios/good/$f.out" > "$BASE/scenarios/cr-strip/$f.out"
done
make_good cross-build;    printf 'B2\n' > "$BASE/scenarios/cross-build/build_id.out"
make_good hidden-workdir
make_good stale-lock
make_good word-boundary;  printf 'XAbilityManagerServiceY\nNotAbilityManagerService\n' > "$BASE/scenarios/word-boundary/abilities.out"
make_good hdc-transport;  echo 1 > "$BASE/scenarios/hdc-transport/abilities.hdcrc"
make_good multi-col;      printf 'ABC123\tdevice\r\nDEF456\tdevice\r\n' > "$BASE/scenarios/multi-col/targets.txt"
make_good bad-uptime;     printf 'garbage uptime\n' > "$BASE/scenarios/bad-uptime/uptime.out"
# --- round-2 scenarios ---
# N1a: decoy __RC__0 in abilities output + real sentinel suppressed (nosent shim)
make_good sentinel-decoy; printf 'System abilities:\nAbilityManagerService\n__RC__0\n' > "$BASE/scenarios/sentinel-decoy/abilities.out"
# N1b: real remote rc=1, late fake __RC__0 appended after the real sentinel (late shim)
make_good sentinel-late;  echo 1 > "$BASE/scenarios/sentinel-late/abilities.rc"; printf '__RC__0\n' > "$BASE/scenarios/sentinel-late/late.txt"
# R1/P5-type: rc=0 prose status line, ability NOT a standalone entry -> must FAIL
make_good abilities-prose; printf 'AbilityManagerService is not responding\n' > "$BASE/scenarios/abilities-prose/abilities.out"
# N3/P6-type: clean target entry + failover-annotated noise line -> must PASS
make_good abilities-failover; printf 'System abilities:\nAbilityManagerService\nRenderService (failover ready)\n' > "$BASE/scenarios/abilities-failover/abilities.out"
# N2: cross-build concurrency scenario (B2 marker; both instances share one case dir)
make_good race-scen;      printf 'B2\n' > "$BASE/scenarios/race-scen/build_id.out"

# ---------- pre-seeded evidence ----------
mkdir -p "$BASE/cases/dup-bootid/out/B1/evidence/boot-1"
printf '%s\n' "$UUID" > "$BASE/cases/dup-bootid/out/B1/evidence/boot-1/boot_id.txt"
mkdir -p "$BASE/cases/stale-lock/out/B1/evidence/.collect-lock"
mkdir -p "$BASE/cases/cross-build-dup/out/B1/evidence/boot-1"
printf '%s\n' "$UUID" > "$BASE/cases/cross-build-dup/out/B1/evidence/boot-1/boot_id.txt"
mkdir -p "$BASE/cases/hidden-workdir/out/B1/evidence/.boot-9.ABCDEF"
printf '%s\n' "$UUID" > "$BASE/cases/hidden-workdir/out/B1/evidence/.boot-9.ABCDEF/boot_id.txt"

# ---------- required six categories (tester's 25) ----------
run_case no-device            no-device        --target ABC123 --build-id B1 --run 1
run_case multi-no-target      multi            --build-id B1 --run 1
run_case cmdfail-hidumper     cmdfail-hidumper --target ABC123 --build-id B1 --run 1
run_case bad-version          bad-version      --target ABC123 --build-id B1 --run 1
run_case bad-build            bad-build        --target ABC123 --build-id B1 --run 1
run_case dup-bootid           good             --target ABC123 --build-id B1 --run 2
run_case normal               good             --target ABC123 --build-id B1 --run 1
run_case normal-rerun         good             --target ABC123 --build-id B1 --run 1
( cd "$BASE/cases/normal" && MOCK_SCENARIO="$BASE/scenarios/good" HDC_BIN="$BASE/bin/hdc" bash "$BASE/cases/normal/scripts/collect-boot.sh" --target ABC123 --build-id B1 --run 1 ) > "$BASE/logs/normal-rerun-samedir.log" 2>&1
printf 'normal-rerun-samedir\t%s\t--target ABC123 --build-id B1 --run 1\n' "$?" >> "$BASE/results.tsv"

# ---------- extra probes (tester's) ----------
run_case multi-with-target    multi            --target DEF456 --build-id B1 --run 1
run_case cmdfail-param        cmdfail-param    --target ABC123 --build-id B1 --run 1
run_case cmdfail-rc1-stdout   cmdfail-rc1-stdout --target ABC123 --build-id B1 --run 1
run_case cmdfail-noise        cmdfail-noise    --target ABC123 --build-id B1 --run 1
run_case falsepass-probe      falsepass-probe  --target ABC123 --build-id B1 --run 1
run_case empty-pid1           empty-pid1       --target ABC123 --build-id B1 --run 1
run_case stale-lock           stale-lock       --target ABC123 --build-id B1 --run 1
run_case bad-bootid           bad-bootid       --target ABC123 --build-id B1 --run 1
run_case missing-mount        missing-mount    --target ABC123 --build-id B1 --run 1
run_case list-fail            list-fail        --target ABC123 --build-id B1 --run 1
run_case cr-strip             cr-strip         --target ABC123 --build-id B1 --run 1
run_case cross-build-dup      cross-build      --target ABC123 --build-id B2 --run 1
run_case hidden-workdir       hidden-workdir   --target ABC123 --build-id B1 --run 1
run_case arg-run4             good             --target ABC123 --build-id B1 --run 4
run_case arg-missing-value    good             --target
run_case arg-unknown          good             --target ABC123 --build-id B1 --run 1 --bogus x

# ---------- round-1 closure cases ----------
run_cross_cwd bypass21-newdir normal good --target ABC123 --build-id B1 --run 1
run_case word-boundary        word-boundary    --target ABC123 --build-id B1 --run 1
run_case hdc-transport        hdc-transport    --target ABC123 --build-id B1 --run 1
run_case multi-col            multi-col        --target ABC123 --build-id B1 --run 1
run_case arg-flag-as-value    good             --target --build-id B1 --run 1
mkdir -p "$BASE/cases/force-unlock/out/B1/evidence/.collect-lock"
run_case force-unlock         good             --target ABC123 --build-id B1 --run 1 --force-unlock
run_case bad-uptime           bad-uptime       --target ABC123 --build-id B1 --run 1

# ---------- round-2 NEW gate cases ----------
# N1a: decoy + truncated sentinel -> fail-closed (nonce last-line+uniqueness)
run_case_shim sentinel-decoy-trunc sentinel-decoy "$BASE/bin/hdc-nosent" --target ABC123 --build-id B1 --run 1
# N1b: late fake after real sentinel -> fail-closed
run_case_shim sentinel-late-fake   sentinel-late  "$BASE/bin/hdc-late"   --target ABC123 --build-id B1 --run 1
# R1/P5-type: prose status bypass -> must FAIL
run_case abilities-prose-bypass abilities-prose --target ABC123 --build-id B1 --run 1
# N3/P6-type: clean target + failover noise -> must PASS
run_case abilities-failover-noise abilities-failover --target ABC123 --build-id B1 --run 1
# R2/P7-type: PTY command-echo preamble -> independent-line assertions tolerate it -> PASS
run_case_shim pty-echo-preamble good "$BASE/bin/hdc-echo" --target ABC123 --build-id B1 --run 1
# N4: --force-unlock over a LIVE holder (pid=1, local host) -> warns but proceeds (rc=0)
mkdir -p "$BASE/cases/force-live-warn/out/B1/evidence/.collect-lock"
printf 'pid=1\nhost=%s\ntimestamp=2026-12-08T00:00:00Z\n' "$(hostname)" > "$BASE/cases/force-live-warn/out/B1/evidence/.collect-lock/info"
run_case force-live-warn good --target ABC123 --build-id B1 --run 1 --force-unlock

# N2: cross-build-id concurrent race (same boot UUID, B1+B2 parallel, shared case dir).
# Gate passes (synthetic rc=0) iff exactly one instance succeeds, one fails, and exactly
# one archive + one index line exist (global lock serializes dedup->archive).
RACE_CASE="$BASE/cases/concurrent-cross-build"
mkdir -p "$RACE_CASE/scripts"
cp "$SCRIPT" "$RACE_CASE/scripts/collect-boot.sh"
RD="$BASE/race-barrier"; mkdir -p "$RD"
( cd "$RACE_CASE" && MOCK_SCENARIO="$BASE/scenarios/good" HDC_BIN="$BASE/bin/hdc-race" RACE_DIR="$RD" \
  bash "$RACE_CASE/scripts/collect-boot.sh" --target ABC123 --build-id B1 --run 1 ) > "$BASE/logs/concurrent-A.log" 2>&1 &
pA=$!
( cd "$RACE_CASE" && MOCK_SCENARIO="$BASE/scenarios/race-scen" HDC_BIN="$BASE/bin/hdc-race" RACE_DIR="$RD" \
  bash "$RACE_CASE/scripts/collect-boot.sh" --target ABC123 --build-id B2 --run 1 ) > "$BASE/logs/concurrent-B.log" 2>&1 &
pB=$!
wait $pA; rcA=$?; wait $pB; rcB=$?
arch=$(find "$RACE_CASE/out" -name boot_id.txt -path '*evidence/boot-*' 2>/dev/null | wc -l | tr -d ' ')
idxlines=0; [[ -f "$RACE_CASE/out/.boot-id-index" ]] && idxlines=$(wc -l < "$RACE_CASE/out/.boot-id-index" | tr -d ' ')
succ=0; [[ "$rcA" == 0 ]] && succ=$((succ+1)); [[ "$rcB" == 0 ]] && succ=$((succ+1))
if (( succ == 1 )) && [[ "$arch" == 1 ]] && [[ "$idxlines" == 1 ]]; then conc_rc=0; else conc_rc=1; fi
printf 'concurrent-cross-build\t%s\trcA=%s rcB=%s archives=%s index=%s\n' "$conc_rc" "$rcA" "$rcB" "$arch" "$idxlines" >> "$BASE/results.tsv"
printf 'CASE %-26s rc=%-3s (rcA=%s rcB=%s archives=%s index=%s)\n' "concurrent-cross-build" "$conc_rc" "$rcA" "$rcB" "$arch" "$idxlines"

# ---------- round-3 NEW gate cases (T5-collect-fix3) ----------
# P10: boot_id normalized output with TWO UUID lines (decoy first) -> fail-closed (count==1).
make_good bootid-multi
printf 'cat: transient glitch\n11111111-2222-3333-4444-555555555555\n%s\n' "$UUID" > "$BASE/scenarios/bootid-multi/boot_id.out"
run_case bootid-multi-uuid bootid-multi --target ABC123 --build-id B1 --run 1

# P13: pid1 output WITHOUT a trailing newline (printf '/init') -> sentinel glued to the
# content line; the split-on-trailing-sentinel fix must still pass (rc=0).
make_good pid1-nonl; printf '/init' > "$BASE/scenarios/pid1-nonl/pid1.out"
run_case pid1-no-trailing-newline pid1-nonl --target ABC123 --build-id B1 --run 1

# P18/M-b: cross-host global lock (host differs) -> NEVER auto-seize; rc=1, lock preserved.
make_good crosshost
mkdir -p "$BASE/cases/global-crosshost/out/.collect-global-lock"
printf 'pid=1\nhost=some-other-host\ntimestamp=2026-12-08T00:00:00Z\n' > "$BASE/cases/global-crosshost/out/.collect-global-lock/info"
run_case global-crosshost crosshost --target ABC123 --build-id B1 --run 1

# P21/M-d: live local global lock + --force-unlock -> seize with WARNING, rc=0.
make_good gforce
mkdir -p "$BASE/cases/global-force-live/out/.collect-global-lock"
printf 'pid=1\nhost=%s\ntimestamp=2026-12-08T00:00:00Z\n' "$(hostname)" > "$BASE/cases/global-force-live/out/.collect-global-lock/info"
run_case global-force-live gforce --target ABC123 --build-id B1 --run 1 --force-unlock

# P22/M-e: external/legacy CRLF boot_id.txt under another build -> dedup must catch it
# (boot_id_of strips CR). B1 run fails (rc=1); exactly one archive remains (the B0 fixture).
make_good crlf-ext
mkdir -p "$BASE/cases/dedup-crlf-external/out/B0/evidence/boot-1"
printf '%s\r\n' "$UUID" > "$BASE/cases/dedup-crlf-external/out/B0/evidence/boot-1/boot_id.txt"
run_case dedup-crlf-external crlf-ext --target ABC123 --build-id B1 --run 1

# P19b: a fake awk (first in PATH) fails ONLY on the capture last-line extraction
# ('NF{l=$0}'); set -E must make the ERR trap inherit into capture() so the scene is
# preserved (failed-*-err-*). Gate rc=0 iff rc=1 AND a scene exists.
FAKEBIN="$BASE/fakebin"; mkdir -p "$FAKEBIN"
REAL_AWK="$(command -v awk)"
cat > "$FAKEBIN/awk" <<'FAKE'
#!/usr/bin/env bash
for a in "$@"; do
  case "$a" in *'NF{l=$0}'*) echo "fake awk: capture last-line fail" >&2; exit 3;; esac
done
exec "__REAL_AWK__" "$@"
FAKE
sed -i "s|__REAL_AWK__|$REAL_AWK|" "$FAKEBIN/awk"
chmod +x "$FAKEBIN/awk"
ERRCASE="$BASE/cases/errtrap-capture-death"
mkdir -p "$ERRCASE/scripts"; cp "$SCRIPT" "$ERRCASE/scripts/collect-boot.sh"
rm -f "$BASE/scenarios/good/hdc-calls.log"
( cd "$ERRCASE" && PATH="$FAKEBIN:$PATH" MOCK_SCENARIO="$BASE/scenarios/good" HDC_BIN="$BASE/bin/hdc" \
  bash "$ERRCASE/scripts/collect-boot.sh" --target ABC123 --build-id B1 --run 1 ) > "$BASE/logs/errtrap-capture-death.log" 2>&1
err_rc=$?
err_scene=$(find "$ERRCASE/out" -type d -name 'failed-*-err-*' 2>/dev/null | wc -l | tr -d ' ')
# P19b gate: the script must FAIL (any non-zero rc — here the fake awk's rc=3 propagates
# via set -e) AND preserve the scene. Without set -E the capture()-internal death would
# lose the scene (err_scene=0), so this is a non-trivial regression proof.
if [[ "$err_rc" != 0 ]] && (( err_scene >= 1 )); then err_gate=0; else err_gate=1; fi
printf 'errtrap-capture-death\t%s\trc=%s scenes=%s\n' "$err_gate" "$err_rc" "$err_scene" >> "$BASE/results.tsv"
printf 'CASE %-26s rc=%-3s (rc=%s scenes=%s)\n' "errtrap-capture-death" "$err_gate" "$err_rc" "$err_scene"

# P4 x10/M-b: cross-build race, 10 trials. Each trial must yield exactly one success,
# one archive, one index line, and NO info-ENOENT / unexpected death (the mkdir->publish
# window must not let a concurrent instance delete a live holder's lock).
race10_ok=0
for t in $(seq 10); do
  RC="$BASE/cases/global-race-$t"; mkdir -p "$RC/scripts"; cp "$SCRIPT" "$RC/scripts/collect-boot.sh"
  make_good "grA$t"; make_good "grB$t"
  printf 'B1\n' > "$BASE/scenarios/grA$t/build_id.out"; printf 'B2\n' > "$BASE/scenarios/grB$t/build_id.out"
  RD="$BASE/gr-barrier-$t"; mkdir -p "$RD"
  ( cd "$RC" && MOCK_SCENARIO="$BASE/scenarios/grA$t" HDC_BIN="$BASE/bin/hdc-race" RACE_DIR="$RD" \
    bash "$RC/scripts/collect-boot.sh" --target ABC123 --build-id B1 --run 1 ) > "$BASE/logs/grA$t.log" 2>&1 & pA=$!
  ( cd "$RC" && MOCK_SCENARIO="$BASE/scenarios/grB$t" HDC_BIN="$BASE/bin/hdc-race" RACE_DIR="$RD" \
    bash "$RC/scripts/collect-boot.sh" --target ABC123 --build-id B2 --run 1 ) > "$BASE/logs/grB$t.log" 2>&1 & pB=$!
  wait $pA; rA=$?; wait $pB; rB=$?
  ar=$(find "$RC/out" -name boot_id.txt -path '*evidence/boot-*' 2>/dev/null | wc -l | tr -d ' ')
  ix=0; [[ -f "$RC/out/.boot-id-index" ]] && ix=$(wc -l < "$RC/out/.boot-id-index" | tr -d ' ')
  sc=0; [[ "$rA" == 0 ]] && sc=$((sc+1)); [[ "$rB" == 0 ]] && sc=$((sc+1))
  death=$(grep -lE 'No such file or directory|Unexpected failure' "$BASE/logs/grA$t.log" "$BASE/logs/grB$t.log" 2>/dev/null | wc -l | tr -d ' ')
  if (( sc == 1 )) && [[ "$ar" == 1 && "$ix" == 1 && "$death" == 0 ]]; then race10_ok=$((race10_ok+1)); fi
done
[[ "$race10_ok" == 10 ]] && gr10_rc=0 || gr10_rc=1
printf 'global-race-x10\t%s\tok=%s/10\n' "$gr10_rc" "$race10_ok" >> "$BASE/results.tsv"
printf 'CASE %-26s rc=%-3s (ok=%s/10)\n' "global-race-x10" "$gr10_rc" "$race10_ok"

# P11 x5/M-b: stale global lock (dead pid) + concurrent takeover, 5 trials. The atomic
# rename-out seize must let exactly one instance win (no EEXIST double-takeover), giving
# exactly one archive + one index line per trial.
stale5_ok=0
for t in $(seq 5); do
  RC="$BASE/cases/global-stale-$t"; mkdir -p "$RC/scripts"; cp "$SCRIPT" "$RC/scripts/collect-boot.sh"
  make_good "gsA$t"; make_good "gsB$t"
  printf 'B1\n' > "$BASE/scenarios/gsA$t/build_id.out"; printf 'B2\n' > "$BASE/scenarios/gsB$t/build_id.out"
  mkdir -p "$RC/out/.collect-global-lock"
  printf 'pid=999999\nhost=%s\ntimestamp=2026-12-08T00:00:00Z\n' "$(hostname)" > "$RC/out/.collect-global-lock/info"
  RD="$BASE/gs-barrier-$t"; mkdir -p "$RD"
  ( cd "$RC" && MOCK_SCENARIO="$BASE/scenarios/gsA$t" HDC_BIN="$BASE/bin/hdc-race" RACE_DIR="$RD" \
    bash "$RC/scripts/collect-boot.sh" --target ABC123 --build-id B1 --run 1 ) > "$BASE/logs/gsA$t.log" 2>&1 & pA=$!
  ( cd "$RC" && MOCK_SCENARIO="$BASE/scenarios/gsB$t" HDC_BIN="$BASE/bin/hdc-race" RACE_DIR="$RD" \
    bash "$RC/scripts/collect-boot.sh" --target ABC123 --build-id B2 --run 1 ) > "$BASE/logs/gsB$t.log" 2>&1 & pB=$!
  wait $pA; rA=$?; wait $pB; rB=$?
  ar=$(find "$RC/out" -name boot_id.txt -path '*evidence/boot-*' 2>/dev/null | wc -l | tr -d ' ')
  ix=0; [[ -f "$RC/out/.boot-id-index" ]] && ix=$(wc -l < "$RC/out/.boot-id-index" | tr -d ' ')
  sc=0; [[ "$rA" == 0 ]] && sc=$((sc+1)); [[ "$rB" == 0 ]] && sc=$((sc+1))
  death=$(grep -lE 'File exists|Unexpected failure' "$BASE/logs/gsA$t.log" "$BASE/logs/gsB$t.log" 2>/dev/null | wc -l | tr -d ' ')
  if (( sc == 1 )) && [[ "$ar" == 1 && "$ix" == 1 && "$death" == 0 ]]; then stale5_ok=$((stale5_ok+1)); fi
done
[[ "$stale5_ok" == 5 ]] && gs5_rc=0 || gs5_rc=1
printf 'global-stale-x5\t%s\tok=%s/5\n' "$gs5_rc" "$stale5_ok" >> "$BASE/results.tsv"
printf 'CASE %-26s rc=%-3s (ok=%s/5)\n' "global-stale-x5" "$gs5_rc" "$stale5_ok"

# ---------- evidence inspection (informational) ----------
{
  echo '== normal evidence tree =='
  find "$BASE/cases/normal/out" -mindepth 1 | sort
  echo '== commands.tsv (name/command/hdc_rc/remote_rc) =='
  cat "$BASE/cases/normal/out/B1/evidence/boot-1/commands.tsv"
  echo '== raw vs normalized present? =='
  ls "$BASE/cases/normal/out/B1/evidence/boot-1/"*.raw.txt
  echo '== boot-id index =='
  cat "$BASE/cases/normal/out/.boot-id-index"
  echo '== cr-strip raw CR counts (should be >0) =='
  for f in "$BASE/cases/cr-strip/out/B1/evidence/boot-1/"*.raw.txt; do printf '%s: %s\n' "$(basename "$f")" "$(grep -c $'\r' "$f" || true)"; done
  echo '== cr-strip normalized CR counts (should be 0) =='
  grep -c $'\r' "$BASE/cases/cr-strip/out/B1/evidence/boot-1/"*.txt 2>/dev/null || true
  echo '== failure scenes preserved (failures dirs) =='
  find "$BASE/cases" -type d -name 'failed-*' | sort
  echo '== leftover locks/working dirs after all cases =='
  find "$BASE/cases" -name '.collect-lock' -o -name '.collect-global-lock' -o -name '.boot-*' | sort
  echo '(end)'
} > "$BASE/logs/evidence-inspection.log" 2>&1

echo '================ RESULTS ================'
cat "$BASE/results.tsv"
echo '================ LOG EXCERPTS ================'
for l in "$BASE/logs/"*.log; do
  case "$l" in *calls.log|*evidence-inspection*) continue;; esac
  echo "--- $(basename "$l")"; head -6 "$l"
done

# ---------- expected-rc verification (regression gate) ----------
declare -A EXPECT=(
  [no-device]=1 [multi-no-target]=2 [cmdfail-hidumper]=1 [bad-version]=1 [bad-build]=1
  [dup-bootid]=1 [normal]=0 [normal-rerun]=0 [normal-rerun-samedir]=1 [multi-with-target]=0
  [cmdfail-param]=1 [cmdfail-rc1-stdout]=1 [cmdfail-noise]=1 [falsepass-probe]=1 [empty-pid1]=1
  [stale-lock]=1 [bad-bootid]=1 [missing-mount]=1 [list-fail]=1 [cr-strip]=0
  [cross-build-dup]=1 [hidden-workdir]=0 [arg-run4]=2 [arg-missing-value]=2 [arg-unknown]=2
  [bypass21-newdir]=1 [word-boundary]=1 [hdc-transport]=1 [multi-col]=0 [arg-flag-as-value]=2
  [force-unlock]=0 [bad-uptime]=1
  [sentinel-decoy-trunc]=1 [sentinel-late-fake]=1 [abilities-prose-bypass]=1
  [abilities-failover-noise]=0 [pty-echo-preamble]=0 [force-live-warn]=0 [concurrent-cross-build]=0
  [bootid-multi-uuid]=1 [pid1-no-trailing-newline]=0 [global-crosshost]=1 [global-force-live]=0
  [dedup-crlf-external]=1 [errtrap-capture-death]=0 [global-race-x10]=0 [global-stale-x5]=0
)
echo '================ VERIFICATION ================'
mismatch=0 total=0
while IFS=$'\t' read -r name rc _args; do
  [[ -z "$name" ]] && continue
  total=$((total+1))
  exp="${EXPECT[$name]:-MISSING}"
  if [[ "$rc" != "$exp" ]]; then
    printf 'MISMATCH %-24s rc=%s expected=%s\n' "$name" "$rc" "$exp"
    mismatch=1
  fi
done < "$BASE/results.tsv"
for name in "${!EXPECT[@]}"; do
  grep -q "^$name"$'\t' "$BASE/results.tsv" || { echo "MISSING CASE: $name"; mismatch=1; }
done

# ---------- R3: evidence STRUCTURE assertions (part of the rc gate) ----------
struct_fail() { printf 'STRUCT-FAIL %s\n' "$1"; mismatch=1; }
NB="$BASE/cases/normal/out/B1/evidence/boot-1"
CB="$BASE/cases/cr-strip/out/B1/evidence/boot-1"
# (a) commands.tsv: header + 7 rows, every line exactly 4 tab-separated fields
if [[ -f "$NB/commands.tsv" ]]; then
  rows=$(wc -l < "$NB/commands.tsv" | tr -d ' ')
  [[ "$rows" == 8 ]] || struct_fail "commands.tsv rows=$rows (expected 8)"
  awk -F'\t' 'NF!=4{bad=1} END{exit bad}' "$NB/commands.tsv" || struct_fail "commands.tsv not 4 columns"
else struct_fail "commands.tsv missing"; fi
# (b) cr-strip: raw retains CR (>0) for all 7; normalized has zero CR
for n in pid1 version build_id boot_id mounts abilities uptime; do
  rawcr=$(grep -c $'\r' "$CB/$n.raw.txt" 2>/dev/null || true)
  [[ "$rawcr" -gt 0 ]] || struct_fail "cr-strip $n.raw.txt CR=$rawcr (expected >0)"
  normcr=$(grep -c $'\r' "$CB/$n.txt" 2>/dev/null || true)
  [[ "$normcr" == 0 ]] || struct_fail "cr-strip $n.txt CR=$normcr (expected 0)"
done
# (c) failure scenes preserved for representative content/transport failures
for c in falsepass-probe bad-version bad-build cmdfail-hidumper word-boundary \
         abilities-prose-bypass sentinel-decoy-trunc sentinel-late-fake hdc-transport; do
  n=$(find "$BASE/cases/$c/out" -type d -name 'failed-*' 2>/dev/null | wc -l | tr -d ' ')
  [[ "$n" -ge 1 ]] || struct_fail "no failure scene for $c"
done
# (d) lock cleanup: only the stale-lock foreign per-build fixture and the global-crosshost
#     foreign global fixture may remain; only the hidden-workdir pre-seeded .boot-* may remain.
leftover_locks=$(find "$BASE/cases" -name '.collect-lock' | sort)
expected_lock="$BASE/cases/stale-lock/out/B1/evidence/.collect-lock"
[[ "$leftover_locks" == "$expected_lock" ]] || struct_fail "leftover .collect-lock: $leftover_locks"
leftover_glock=$(find "$BASE/cases" -name '.collect-global-lock' | sort)
expected_glock="$BASE/cases/global-crosshost/out/.collect-global-lock"
[[ "$leftover_glock" == "$expected_glock" ]] || struct_fail "leftover .collect-global-lock: $leftover_glock"
leftover_boot=$(find "$BASE/cases" -type d -name '.boot-*' | sort)
expected_boot="$BASE/cases/hidden-workdir/out/B1/evidence/.boot-9.ABCDEF"
[[ "$leftover_boot" == "$expected_boot" ]] || struct_fail "leftover .boot-*: $leftover_boot"
# (e) N4 live-lock seize must emit a WARNING
grep -q 'WARNING' "$BASE/logs/force-live-warn.log" || struct_fail "force-live-warn did not warn"
# (f) N2 concurrency: exactly one archive, one index line (already gated via synthetic rc)
[[ -f "$BASE/cases/concurrent-cross-build/out/.boot-id-index" ]] || struct_fail "concurrent index missing"
# (g) round-3 structure assertions
# M-a: no-device path must give the clean message, NOT a bash unbound-variable crash.
grep -q 'HDC target is not connected' "$BASE/logs/no-device.log" || struct_fail "no-device missing clean message"
if grep -q 'unbound variable' "$BASE/logs/no-device.log"; then struct_fail "no-device bash unbound-variable crash (M-a)"; fi
# M-b/P18: cross-host global lock must be PRESERVED (not seized/modified) and no archive made.
grep -q 'host=some-other-host' "$BASE/cases/global-crosshost/out/.collect-global-lock/info" || struct_fail "crosshost global lock seized/modified"
ch_arch=$(find "$BASE/cases/global-crosshost/out" -name boot_id.txt -path '*evidence/boot-*' 2>/dev/null | wc -l | tr -d ' ')
[[ "$ch_arch" == 0 ]] || struct_fail "crosshost created an archive (should refuse)"
# M-d/P21: global live-lock force seize must emit a WARNING.
grep -q 'WARNING' "$BASE/logs/global-force-live.log" || struct_fail "global-force-live did not warn"
# M-e/P22: exactly one archive (the B0 CRLF fixture); B1 must not have archived.
crlf_arch=$(find "$BASE/cases/dedup-crlf-external/out" -name boot_id.txt -path '*evidence/boot-*' 2>/dev/null | wc -l | tr -d ' ')
[[ "$crlf_arch" == 1 ]] || struct_fail "dedup-crlf-external archives=$crlf_arch (expected 1)"
# P13: no-trailing-newline pid1 must normalize to exactly '/init' and archive successfully.
p13="$BASE/cases/pid1-no-trailing-newline/out/B1/evidence/boot-1"
[[ -f "$p13/pid1.txt" ]] || struct_fail "pid1-no-trailing-newline not archived"
[[ "$(cat "$p13/pid1.txt" 2>/dev/null)" == "/init" ]] || struct_fail "pid1-no-trailing-newline normalized != /init"
# P10: multi-UUID boot_id must fail-closed with a preserved scene, no archive.
p10_scene=$(find "$BASE/cases/bootid-multi-uuid/out" -type d -name 'failed-*' 2>/dev/null | wc -l | tr -d ' ')
[[ "$p10_scene" -ge 1 ]] || struct_fail "bootid-multi-uuid no failure scene"
p10_arch=$(find "$BASE/cases/bootid-multi-uuid/out" -name boot_id.txt -path '*evidence/boot-*' 2>/dev/null | wc -l | tr -d ' ')
[[ "$p10_arch" == 0 ]] || struct_fail "bootid-multi-uuid archived despite multi-UUID"

if (( mismatch )); then
  echo "REGRESSION FAIL ($total cases ran)"
  exit 1
fi
echo "ALL $total CASES MATCH EXPECTED RC + STRUCTURE GATE PASS"
exit 0