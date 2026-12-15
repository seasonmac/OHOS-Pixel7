#!/usr/bin/env bash
# collect-boot.sh — collect per-boot evidence from an OpenHarmony device via hdc.
# Requires bash >=3.2 (with the empty-array guard below; no mapfile / bash4-only
# constructs) + standard coreutils and either flock or Python 3. mktemp uses an explicit template (BSD-safe).
# NOTE: the test harness (tests/collect-boot/run-mock-tests.sh) needs bash >=4
# (associative arrays) + python3.
#
# Hardening (T5-collect-fix round 1 + round 2 / fix2 + round 3 / fix3):
#   C1/N1 remote exit codes: hdc shell does NOT propagate the remote command's rc
#      (host/main.cpp:650 _exit(0); daemon PTY streaming only; rust identical).
#      Each command is wrapped '<cmd>; echo "__RC_<nonce>_$?"' with a per-call random
#      nonce. Parsing requires the LAST non-empty line to exactly match
#      ^__RC_<nonce>_[0-9]+$ AND that nonce token to be unique in the whole output;
#      otherwise fail-closed. (Closes N1a decoy+truncation, N1b late fake.)
#   P13 a sentinel glued to the final content line (remote output had no trailing
#      newline) is split onto its own line before the last-line check, so e.g.
#      printf '/init' (no \n) no longer false-fails.
#   R1/N3 abilities: target must be a STANDALONE list line (whole-line, indent
#      tolerated); noise filter uses word boundaries (no substring over-kill of
#      legit lines such as 'failover'). OHOS7_REQUIRED_ABILITY validated as identifier.
#   R2 version/build/boot/pid1/uptime assertions match an INDEPENDENT line (tolerate
#      a PTY command-echo preamble), not head -1 / whole-file equality.
#   P10 boot_id normalized output must contain EXACTLY ONE UUID line (count==1);
#      multiple UUID lines fail-closed (prevents archiving a decoy boot_id).
#   I1 commands.tsv (command / hdc rc / remote rc); per-command stderr is the hdc
#      CLIENT local stderr (remote stderr merges into stdout/raw on the PTY path);
#      failure scenes preserved under out/<id>/failures/.
#   I2 byte-level <name>.raw.txt + normalized <name>.txt.
#   I3/N2 evidence root anchored to repo root (readlink -f, symlink-safe); cross-build
#      boot-id dedup via out/.boot-id-index (field-exact) + filesystem scan; the
#      dedup->archive section is serialized by a GLOBAL lock (out/.collect-global-lock).
#   M-b global lock: atomic info publish (mkdir claim + immediate info rename);
#      no-info locks use an mtime grace period (closes the mkdir->publish window);
#      stale locks are seized by atomic rename-out (closes the EEXIST double-takeover);
#      cross-host locks are NEVER auto-seized (error unless --force-unlock); cleanup
#      verifies an ownership token before deleting (never deletes another holder's lock).
#   M-d global lock supports --force-unlock (with WARNING), same semantics as the
#      per-build evidence lock.
#   M-e boot_id_of strips CR first so external/legacy CRLF boot_id.txt files are
#      still caught by dedup.
#   N5/P19b index written AFTER mv; set -E (errtrace) makes the ERR trap inherit into
#      functions/command substitutions so an unexpected death inside capture() still
#      preserves the scene; on_err/fail date has a fallback.
#   I4/N4/N7 lock records pid/host/timestamp/token; stale detection is host-aware and
#      EPERM-aware; --force-unlock WARNS when seizing a LIVE holder's lock.
#   M-a bash 3.2: empty-array expansion guarded (${arr[@]+"${arr[@]}"}); mktemp templates.
#   M1-M6 explicit errors; hdc-failure vs no-device; multi-device candidates; strict
#      arg parse; first-column target parse; /proc/uptime freshness + format assertion.
set -Eeuo pipefail

hdc_bin="${HDC_BIN:-hdc}"
required_ability="${OHOS7_REQUIRED_ABILITY:-AbilityManagerService}"
# N7/R1: ability name must be a plain identifier so it cannot weaken the assertion
# via regex metacharacters (used in a whole-line grep -E below).
if [[ ! "$required_ability" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]]; then
  printf 'OHOS7_REQUIRED_ABILITY must be a plain identifier: %s\n' "$required_ability" >&2
  exit 2
fi

# --- I3/N7: anchor evidence root to this script's repo root (symlink-safe, cwd-independent) ---
self="$0"
if command -v readlink >/dev/null 2>&1; then
  self="$(readlink -f "$0" 2>/dev/null || printf '%s' "$0")"
fi
repo_root="$(cd "$(dirname "$self")/.." && pwd)"
out_base="$repo_root/out"

target= build_id= run= force_unlock=0
usage() {
  printf 'Pass --target <device>, --build-id <id> and --run <1|2|3> [--force-unlock].\n' >&2
}
while (( $# > 0 )); do
  case "$1" in
    --force-unlock) force_unlock=1; shift; continue ;;
    --target|--build-id|--run)
      # M5: do not swallow a following flag as this option's value.
      if (( $# < 2 )) || [[ "$2" == --* ]]; then
        printf 'Missing value for %s\n' "$1" >&2; exit 2
      fi
      case "$1" in
        --target) target="$2" ;;
        --build-id) build_id="$2" ;;
        --run) run="$2" ;;
      esac
      shift 2 ;;
    *) printf 'Unknown argument: %s\n' "$1" >&2; exit 2 ;;
  esac
done
if [[ ! "$build_id" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ || ! "$run" =~ ^[1-3]$ ]]; then
  usage; exit 2
fi

# --- M2/M6: list targets, distinguish hdc failure from no-device ---
# M-a: explicit mktemp template (BSD mktemp rejects a bare mktemp).
list_err="$(mktemp "${TMPDIR:-/tmp}/collect-list.XXXXXX")"
list_out="$("$hdc_bin" list targets 2>"$list_err")" && list_rc=0 || list_rc=$?
if (( list_rc != 0 )); then
  printf 'hdc list targets failed (rc=%s): %s\n' "$list_rc" "$(tr -d '\r' <"$list_err")" >&2
  rm -f "$list_err"; exit 1
fi
rm -f "$list_err"
# M6/N6: first column only; drop empty/[Empty] placeholders (literal). while-read
# instead of mapfile so the script runs on bash 3.2 (no bash4 dependency).
candidates=()
while IFS= read -r line; do
  [[ -n "$line" ]] && candidates+=("$line")
done < <(printf '%s\n' "$list_out" | tr -d '\r' | awk 'NF && $1!="[Empty]" {print $1}')
if [[ -z "$target" ]]; then
  usage
  # M4: print candidates when multiple devices are present.
  if (( ${#candidates[@]} > 1 )); then
    printf 'Multiple devices connected; specify --target. Candidates:\n' >&2
    printf '  %s\n' "${candidates[@]}" >&2
  fi
  exit 2
fi
connected=0
# M-a: guard the empty-array expansion — bash <4.4 treats "${candidates[@]}" on an
# empty array as unbound under set -u; ${arr[@]+"${arr[@]}"} expands to nothing safely.
for c in ${candidates[@]+"${candidates[@]}"}; do [[ "$c" == "$target" ]] && connected=1; done
if (( ! connected )); then
  printf 'HDC target is not connected: %s\n' "$target" >&2; exit 1
fi

evidence="$out_base/$build_id/evidence"
mkdir -p "$evidence"
lock="$evidence/.collect-lock"
global_lock="$out_base/.collect-global-lock"
working= lock_owned=0 global_owned=0
lock_token="$$.$RANDOM.$RANDOM"
global_token="$$.$RANDOM.$RANDOM"
cleanup() {
  if [[ -n "$working" && -d "$working" ]]; then rm -rf "$working"; fi
  # M-b: only delete a lock we still own (ownership token match) — never another
  # holder's lock. rm -rf because lock dirs contain holder info.
  if (( lock_owned )) && [[ -f "$lock/info" ]] && grep -Fxq "token=$lock_token" "$lock/info" 2>/dev/null; then
    rm -rf "$lock" 2>/dev/null || true
  fi
  if (( global_owned )) && [[ -f "$global_lock/info" ]] && grep -Fxq "token=$global_token" "$global_lock/info" 2>/dev/null; then
    rm -rf "$global_lock" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# --- I1: preserve failure scene, then exit non-zero with an explicit message ---
fail() {
  printf '%s\n' "$1" >&2
  if [[ -n "$working" && -d "$working" ]]; then
    local ts fdir
    ts="$(date -u +%Y%m%dT%H%M%SZ 2>/dev/null || printf 'ts-unknown-%s' "$$")"
    fdir="$out_base/$build_id/failures/failed-$run-$ts-$$"
    mkdir -p "$(dirname "$fdir")"
    mv "$working" "$fdir"
    working=
    printf 'Failure scene preserved: %s\n' "$fdir" >&2
  fi
  exit 1
}
# N5/P19b: unexpected set -e death (mktemp/mv/disk-full, or a failing tool inside
# capture()) also preserves the scene. set -E makes this trap inherit into functions
# and command substitutions. date has a fallback so scene preservation survives a
# missing date binary.
on_err() {
  local rc=$? line="$1"
  printf 'Unexpected failure (rc=%s) near line %s\n' "$rc" "$line" >&2
  if [[ -n "$working" && -d "$working" ]]; then
    local ts fdir
    ts="$(date -u +%Y%m%dT%H%M%SZ 2>/dev/null || printf 'ts-unknown-%s' "$$")"
    fdir="$out_base/$build_id/failures/failed-$run-$ts-err-$$"
    mkdir -p "$(dirname "$fdir")"
    mv "$working" "$fdir" && working=
    printf 'Failure scene preserved: %s\n' "$fdir" >&2
  fi
}
trap 'on_err $LINENO' ERR

# N7: holder liveness — host-aware (cross-host pid is meaningless) and EPERM-aware
# (a process owned by another user still exists -> /proc check on Linux).
holder_alive() { # $1=pid $2=host ; 0=alive/verifiable-local, 1=dead-or-unverifiable
  local pid="$1" host="$2"
  [[ -z "$pid" ]] && return 1
  if [[ -n "$host" && "$host" != "$(hostname)" ]]; then return 1; fi
  if kill -0 "$pid" 2>/dev/null; then return 0; fi
  if [[ -d "/proc/$pid" ]]; then return 0; fi
  return 1
}

# --- I4: per-build evidence lock with pid/host/timestamp/token + stale detection ---
if ! mkdir "$lock" 2>/dev/null; then
  info=; [[ -f "$lock/info" ]] && info="$(cat "$lock/info" 2>/dev/null || true)"
  holder_pid="$(printf '%s\n' "$info" | sed -n 's/^pid=//p')"
  holder_host="$(printf '%s\n' "$info" | sed -n 's/^host=//p')"
  stale=0
  if [[ -z "$info" ]]; then
    stale=1   # legacy/empty lock with no holder info
  elif ! holder_alive "$holder_pid" "$holder_host"; then
    stale=1
  fi
  if (( force_unlock )); then
    # N4: warn when seizing a LIVE holder's lock (explicit flag still proceeds).
    if (( ! stale )); then
      printf 'WARNING: --force-unlock is seizing a LIVE lock (pid=%s host=%s); a concurrent collection may be disrupted.\n' "$holder_pid" "$holder_host" >&2
    fi
    rm -rf "$lock"
    mkdir "$lock" || fail "Cannot acquire evidence lock: $lock"
  else
    printf 'Evidence collection lock exists: %s\n' "$lock" >&2
    [[ -n "$info" ]] && printf 'Lock holder info:\n%s\n' "$info" >&2
    if (( stale )); then
      printf 'Lock appears STALE (holder dead, cross-host, or no holder info).\n' >&2
      printf 'Remove it with: rmdir "%s" (or rm -rf if non-empty), or rerun with --force-unlock.\n' "$lock" >&2
    else
      printf 'Lock is held by a live process (pid=%s). Wait, or rerun with --force-unlock if certain.\n' "$holder_pid" >&2
    fi
    exit 1
  fi
fi
lock_owned=1
printf 'pid=%s\nhost=%s\ntimestamp=%s\ntoken=%s\n' "$$" "$(hostname)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$lock_token" >"$lock/info"

final="$evidence/boot-$run"
if [[ -e "$final" ]]; then fail "Evidence already exists: $final"; fi
working="$(mktemp -d "$evidence/.boot-$run.XXXXXX")"
printf 'name\tcommand\thdc_rc\tremote_rc\n' >"$working/commands.tsv"

# --- C1/N1/I1/I2/M1/P13: capture with nonce sentinel + raw/normalized/stderr ---
capture() {
  local name="$1" command="$2"
  local raw="$working/$name.raw.txt" norm="$working/$name.txt" err="$working/$name.stderr.txt"
  local nonce wrapped hdc_rc=0 remote_rc= body last count
  nonce="$(printf '%04x%04x%04x' "$RANDOM" "$RANDOM" "$RANDOM")"
  wrapped="${command}; echo \"__RC_${nonce}_\$?\""
  "$hdc_bin" -t "$target" shell "$wrapped" >"$raw" 2>"$err" && hdc_rc=0 || hdc_rc=$?
  body="$(tr -d '\r' <"$raw")"
  # P13: if the remote command output had no trailing newline, the sentinel is glued
  # to the final content line (e.g. '/init__RC_<nonce>_0'). Split such a trailing
  # sentinel onto its own line so the last-line check and normalization still work.
  # POSIX awk (match/substr/RSTART) — portable across GNU/BSD.
  body="$(printf '%s\n' "$body" | awk -v n="$nonce" '
    match($0, "__RC_" n "_[0-9]+$") {
      pre = substr($0, 1, RSTART-1); suf = substr($0, RSTART)
      if (pre != "") print pre
      print suf; next
    } { print }')"
  # normalized: strip CR (already in body) and drop the exact sentinel line whole
  # (grep -v removes the line incl. newline -> no trailing blank, fixes N7 cosmetic).
  printf '%s\n' "$body" | grep -vE "^__RC_${nonce}_[0-9]+$" >"$norm" || true
  # N1: sentinel must be the LAST non-empty line, exact match, and unique in output.
  last="$(printf '%s\n' "$body" | awk 'NF{l=$0} END{print l}')"
  count="$(printf '%s\n' "$body" | grep -cE "^__RC_${nonce}_[0-9]+$" || true)"
  if [[ "$last" =~ ^__RC_${nonce}_[0-9]+$ ]] && (( count == 1 )); then
    remote_rc="${last##*_}"
  fi
  printf '%s\t%s\t%s\t%s\n' "$name" "$command" "$hdc_rc" "${remote_rc:-NA}" >>"$working/commands.tsv"
  if (( hdc_rc != 0 )); then
    fail "hdc transport failed for '$name' (rc=$hdc_rc); stderr: $(tr -d '\r' <"$err")"
  fi
  if [[ -z "$remote_rc" ]]; then
    fail "Missing/invalid remote exit-code sentinel for '$name' (nonce=$nonce; requires unique last-line match; output truncated/forged or command did not run)"
  fi
  # string compare avoids octal interpretation of leading-zero tokens (N1 side-fix).
  if [[ "$remote_rc" != "0" ]]; then
    fail "Remote command failed for '$name' (remote rc=$remote_rc); stderr: $(tr -d '\r' <"$err")"
  fi
  [[ -s "$norm" ]] || fail "Empty output for '$name'"
}

capture pid1     'readlink /proc/1/exe'
capture version  'param get const.ohos.fullname'
capture build_id 'cat /vendor/etc/ohos7-build-id'
capture boot_id  'cat /proc/sys/kernel/random/boot_id'
capture mounts   'cat /proc/mounts'
capture abilities 'hidumper -ls'
capture uptime   'cat /proc/uptime'   # M6 freshness

# --- per-command format assertions (R2: independent-line match tolerates PTY echo) ---
grep -Eq '^([^[:space:]]*/)?init$' "$working/pid1.txt" || fail "PID 1 is not init: $(cat "$working/pid1.txt")"
grep -Eq '^OpenHarmony-7\.0([.]|$)' "$working/version.txt" || fail "OpenHarmony 7.0 version not found in output: $(cat "$working/version.txt")"
grep -Fxq -- "$build_id" "$working/build_id.txt" || fail "Unexpected build marker on $target (expected '$build_id'): $(cat "$working/build_id.txt")"
# P10: require EXACTLY ONE UUID line in the normalized boot_id output; multiple UUID
# lines (e.g. a decoy UUID prepended) fail-closed so we never archive a wrong boot_id.
boot_id_count="$(grep -Ec '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$' "$working/boot_id.txt" || true)"
if [[ "$boot_id_count" != "1" ]]; then
  fail "boot_id output must contain exactly one UUID line (found $boot_id_count): $(cat "$working/boot_id.txt")"
fi
boot_id="$(grep -Eo '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$' "$working/boot_id.txt")"
grep -Eq '^[0-9]+([.][0-9]+)? [0-9]+([.][0-9]+)?$' "$working/uptime.txt" ||
  fail "Malformed /proc/uptime output: $(cat "$working/uptime.txt")"
awk '$2=="/usr" || $2=="/system" {system_found=1} $2=="/vendor" {vendor=1}
     $2=="/data" {data=1} END {exit !(system_found && vendor && data)}' "$working/mounts.txt" ||
  fail "Required system, vendor, or data mount is missing."
# R1/N3: word-boundary noise filter (keeps legit 'failover' lines), then require the
# target ability as a STANDALONE list line (indent tolerated) — prose/status lines
# such as 'AbilityManagerService is not responding' are NOT valid list entries.
grep -ivE '(^|[^[:alnum:]])(error|fail)(ed|ure|s)?([^[:alnum:]]|$)' "$working/abilities.txt" >"$working/abilities.clean.txt" || true
grep -Eq "^[[:space:]]*${required_ability}[[:space:]]*$" "$working/abilities.clean.txt" ||
  fail "Required system ability '$required_ability' not present as a standalone list entry."

printf '%s\n' "$target" >"$working/target.txt"
date -u '+%Y-%m-%dT%H:%M:%SZ' >"$working/timestamp.txt"

# --- N2/M-b/M-d: GLOBAL lock serializes dedup -> archive across build-ids ---
mkdir -p "$out_base"
GLOBAL_GRACE=10   # seconds: a no-info lock younger than this is mid-publish, not stale
lock_age() { # $1=dir ; best-effort age in seconds (0 if unknown)
  local now mt
  now="$(date +%s 2>/dev/null || echo 0)"
  mt="$(stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || echo "$now")"
  echo $(( now - mt ))
}
seize_global() { # atomically rename a stale lock out of the way; 0 only if we won the rename
  local dead="$global_lock.stale.$$.$RANDOM"
  if mv "$global_lock" "$dead" 2>/dev/null; then
    rm -rf "$dead" 2>/dev/null || true
    return 0
  fi
  return 1
}
acquire_global() {
  local tries=0 ginfo gpid ghost age tmpinfo
  while (( tries < 100 )); do
    tries=$((tries+1))
    if mkdir "$global_lock" 2>/dev/null; then
      global_owned=1
      # M-b: publish info atomically — write a temp file then rename it into the lock
      # dir, so the lock never lingers without info beyond a microsecond window.
      tmpinfo="$out_base/.ginfo.$$.$RANDOM"
      printf 'pid=%s\nhost=%s\ntimestamp=%s\ntoken=%s\n' "$$" "$(hostname)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$global_token" >"$tmpinfo"
      mv "$tmpinfo" "$global_lock/info"
      return 0
    fi
    ginfo=; [[ -f "$global_lock/info" ]] && ginfo="$(cat "$global_lock/info" 2>/dev/null || true)"
    gpid="$(printf '%s\n' "$ginfo" | sed -n 's/^pid=//p')"
    ghost="$(printf '%s\n' "$ginfo" | sed -n 's/^host=//p')"
    if [[ -z "$ginfo" ]]; then
      # M-b: no-info lock — distinguish the mkdir->publish window (fresh => live)
      # from a crash-before-publish (old => stale) via an mtime grace period.
      age="$(lock_age "$global_lock")"
      if (( age < GLOBAL_GRACE )); then
        fail "Global boot-id lock is being acquired by another process (no holder info yet, age=${age}s); retry shortly."
      fi
      if seize_global; then continue; fi
      sleep 1; continue
    fi
    # M-b: cross-host lock — pid liveness is unverifiable; NEVER auto-seize.
    if [[ -n "$ghost" && "$ghost" != "$(hostname)" ]]; then
      if (( force_unlock )); then
        printf 'WARNING: --force-unlock is seizing a CROSS-HOST global lock (pid=%s host=%s); liveness cannot be verified.\n' "$gpid" "$ghost" >&2
        if seize_global; then continue; fi
        sleep 1; continue
      fi
      fail "Global boot-id lock is held on another host (pid=$gpid host=$ghost); cannot verify liveness, refusing auto-seize. Use --force-unlock if certain."
    fi
    if holder_alive "$gpid" "$ghost"; then
      # M-d: --force-unlock seizes a live global lock with a WARNING (same as per-build).
      if (( force_unlock )); then
        printf 'WARNING: --force-unlock is seizing a LIVE global lock (pid=%s host=%s); a concurrent collection may be disrupted.\n' "$gpid" "$ghost" >&2
        if seize_global; then continue; fi
        sleep 1; continue
      fi
      fail "Another collection holds the global boot-id lock (pid=$gpid host=$ghost); retry later."
    fi
    # dead local holder: stale -> seize atomically (rename-out closes the EEXIST race).
    if seize_global; then continue; fi
    sleep 1; continue
  done
  fail "Cannot acquire global boot-id lock after $tries attempts: $global_lock"
}
# Serialize the read -> stale rename -> new owner publication interval.
# Otherwise a second reaper can move the first winner's NEW directory
# between mkdir and publishing info. Keep the guard inode across runs.
{
  if command -v flock >/dev/null 2>&1; then
    flock -n 8 || fail "Global boot-id lock is being acquired; retry later."
  else
    python3 -c 'import fcntl; fcntl.flock(0, fcntl.LOCK_EX | fcntl.LOCK_NB)' <&8 ||
      fail "Cannot guard global lock acquisition. Check Python 3 or install flock."
  fi
  acquire_global
} 8>>"$out_base/.collect-global-guard"

# --- I3/M-e: cross-build boot-id dedup (field-exact index + filesystem scan) ---
# R2: extract the UUID as an independent line (tolerate a PTY echo preamble in the
# archived boot_id.txt). M-e: strip CR first so external/legacy CRLF files match too.
boot_id_of() { tr -d '\r' <"$1" 2>/dev/null | grep -Eo '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$' | head -1 || true; }
index="$out_base/.boot-id-index"
if [[ -f "$index" ]] && awk -F'\t' -v id="$boot_id" '$1==id{f=1} END{exit !f}' "$index"; then
  fail "Boot ID already recorded (index): $boot_id"
fi
for previous in "$out_base"/*/evidence/boot-*/boot_id.txt; do
  if [[ -f "$previous" && "$(boot_id_of "$previous")" == "$boot_id" ]]; then
    fail "Boot ID was already recorded: $boot_id (in $previous)"
  fi
done
# NOTE: leftover hidden working dirs (.boot-*) deliberately do NOT participate in
# dedup (tester #22 expected success): a crashed attempt archived no evidence, so
# retrying the same boot is legitimate; concurrency is guarded by the locks above.

# N5: archive FIRST (mv), then write the index; recheck uniqueness and roll back on
# conflict. The index rewrite below is atomic (temp + mv) and runs INSIDE the global
# lock, so no orphan index line can survive a rollback.
mv "$working" "$final"
working=
printf '%s\t%s\t%s\t%s\t%s\n' "$boot_id" "$build_id" "$run" "$target" "$(cat "$final/timestamp.txt")" >>"$index"
cnt=0
for f in "$out_base"/*/evidence/boot-*/boot_id.txt; do
  if [[ -f "$f" && "$(boot_id_of "$f")" == "$boot_id" ]]; then cnt=$((cnt+1)); fi
done
if (( cnt != 1 )); then
  # rollback: remove our archive and our index line, then fail (belt-and-suspenders;
  # under the global lock this should never trigger).
  rm -rf "$final"
  tmpidx="$(mktemp "${TMPDIR:-/tmp}/collect-idx.XXXXXX")"
  awk -F'\t' -v id="$boot_id" -v b="$build_id" -v r="$run" '!($1==id && $2==b && $3==r)' "$index" >"$tmpidx" && mv "$tmpidx" "$index"
  fail "Boot ID uniqueness violated after archive (count=$cnt); rolled back $final."
fi
# release global lock (M-b: token-guarded so we never delete another holder's lock;
# guard the rm so a release failure cannot flip the exit code after archive+index).
if [[ -f "$global_lock/info" ]] && grep -Fxq "token=$global_token" "$global_lock/info" 2>/dev/null; then
  rm -rf "$global_lock" 2>/dev/null || true
fi
global_owned=0
printf 'Recorded boot %s for %s in %s\n' "$run" "$target" "$final"