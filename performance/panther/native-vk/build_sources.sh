#!/usr/bin/env bash
# Run on the Mac against a private copy of the matching incremental build.
set -euo pipefail
export LC_ALL=C COPYFILE_DISABLE=1
src=$(cd "$(dirname "$0")" && pwd)
: "${REMOTE:?SSH host}" "${OUT:?build output relative to home}"
[[ "$OUT" =~ ^[a-zA-Z0-9_./-]+$ ]]
work=$(mktemp -d "$PWD/panther-objects.XXXXXXXX")
cd "$work"
socket=$(mktemp -d /tmp/panther-ssh.XXXXXXXX)
opts=(-o "ControlPath=$socket/control" -o ControlMaster=auto -o ControlPersist=45)
trap 'ssh -S "$socket/control" -O exit "$REMOTE" 2>/dev/null || true; rmdir "$socket" 2>/dev/null || true' EXIT
for module in skia gan rs loader allocator; do
  dir=$(ssh "${opts[@]}" "$REMOTE" "cd $OUT && mktemp -d diag162.XXXXXXXX")
  [[ "$dir" =~ ^diag162\.[A-Za-z0-9]{8}$ ]]
  echo "$module $dir" |tee -a builds
  case "$module" in
    loader|allocator) scp "${opts[@]}" "$src/egl/$module.py" "$REMOTE:$OUT/$dir/build.py";;
    *) case "$module" in
         skia) files=(build.py verify.py);;
         gan) files=(build.py native.cpp);;
         rs) files=(build.py native.h capture.h metrics.h video.h);;
       esac
       tar -C "$src/$module" -cf - "${files[@]}" |ssh "${opts[@]}" "$REMOTE" "cd $OUT && tar xf - -C $dir";;
  esac
  case "$module" in
    skia) skia=$dir; target=libskia_canvaskit.z.so;;
    gan) ssh "${opts[@]}" "$REMOTE" "cd $OUT && cp $skia/gpu.ninja $dir/"; target=native.o;;
    rs) target=librender_service.z.so;;
    loader) target=libEGL.so;;
    allocator) target=libdisplay_buffer_vendor.z.so;;
  esac
  ssh "${opts[@]}" "$REMOTE" "cd $OUT && python3 $dir/build.py && sha256sum $dir/$target"
  if [[ "$module" == skia ]]; then
    ssh "${opts[@]}" "$REMOTE" "cd $OUT && python3 $dir/verify.py thirdparty/skia/$target $dir/$target"
  fi
  digest=$(ssh "${opts[@]}" "$REMOTE" "cd $OUT && sha256sum $dir/$target")
  scp "${opts[@]}" "$REMOTE:$OUT/$dir/$target" .
  echo "${digest%% *}  $target" | shasum -a256 -c -
done
echo "$work"
