#!/usr/bin/env bash
umask 077
set -eu
mkdir "$1"; cd "$1"
phone(){ hdc -t "${HDC_TARGET:?Set HDC_TARGET}" shell "$@"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d "[:space:]")" = panther
phone 'power-shell wakeup; sleep 1; hidumper -s WindowManagerService -a "-a" | grep Focus'
phone 'aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher; sleep 2; hidumper -s RenderService -a "fpsClear composer"; date +%T.%3N
for i in 1 2 3 4; do cat /proc/uptime; aa start -a EntryAbility -b com.wathinst.ohbili; sleep 2; cat /proc/uptime; aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher; sleep 2; done
date +%T.%3N; hidumper -s RenderService -a "fps composer"' > fps
phone 'hilog -x' > log
head -38 fps; grep -E 'RSJankStats|findWindow err|InputWindowsManager:.*null' log | tail -14
