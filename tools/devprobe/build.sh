#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
src=$PWD
studio=${STUDIO:-/Applications/DevEco-Studio.app/Contents}
export JAVA_HOME="$studio/jbr/Contents/Home" DEVECO_SDK_HOME="$studio/sdk"
export OHOS_BASE_SDK_HOME="${OHOS_BASE_SDK_HOME:-$HOME/Library/OpenHarmony/Sdk}"
export PATH="$studio/tools/node/bin:$JAVA_HOME/bin:$studio/tools/ohpm/bin:$PATH"
work=$(mktemp -d /private/tmp/devprobe.XXXXXXXX)
echo "$work"
cp -R app "$work/"
if [[ ${WITH_GNSS:-0} == 1 ]]; then
  [[ ${WITH_SPEAKER:-0} == 0 && ${WITH_NETWORK:-0} == 0 && ${WITH_MIC:-0} == 0 && ${PERIPHERAL_STATUS:-0} == 0 && ${HAPTIC_PRESETS:-0} == 0 && ${CAMERA_LIST:-0} == 0 && ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  python3 "$src/../gnss/prepare_hap.py" "$work/app/entry/src/main"
fi
if [[ ${WITH_SPEAKER:-0} == 1 ]]; then
  [[ ${WITH_NETWORK:-0} == 0 && ${WITH_MIC:-0} == 0 && ${PERIPHERAL_STATUS:-0} == 0 && ${HAPTIC_PRESETS:-0} == 0 && ${CAMERA_LIST:-0} == 0 && ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  main="$work/app/entry/src/main"
  cp "$src/../audio/Speaker.ets" "$main/ets/pages/Index.ets"
  python3 - "$main/module.json5" <<'PYTHON'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
manifest = json.loads(p.read_text())
del manifest['module']['requestPermissions']
p.write_text(json.dumps(manifest))
profile = p.parents[3]/'build-profile.json5'
project = json.loads(profile.read_text())
project['app']['products'][0]['compatibleSdkVersion'] = 20
profile.write_text(json.dumps(project))
PYTHON
fi
if [[ ${WITH_NETWORK:-0} == 1 ]]; then
  [[ ${WITH_MIC:-0} == 0 && ${PERIPHERAL_STATUS:-0} == 0 && ${HAPTIC_PRESETS:-0} == 0 && ${CAMERA_LIST:-0} == 0 && ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  sed -i '' -e 's/permission.GYROSCOPE/permission.INTERNET/' \
    -e 's/permission.VIBRATE/permission.GET_NETWORK_INFO/' "$work/app/entry/src/main/module.json5"
  cp "$src/../wifi/Index.ets" "$work/app/entry/src/main/ets/pages/"
fi
if [[ ${WITH_MIC:-0} == 1 ]]; then
  [[ ${PERIPHERAL_STATUS:-0} == 0 && ${HAPTIC_PRESETS:-0} == 0 && ${CAMERA_LIST:-0} == 0 && ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  python3 "$src/../audio/prepare_mic.py" "$work/app/entry/src/main"
fi
if [[ ${PERIPHERAL_STATUS:-0} == 1 ]]; then
  [[ ${HAPTIC_PRESETS:-0} == 0 && ${CAMERA_LIST:-0} == 0 && ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  sed -i '' -e 's/permission.GYROSCOPE/permission.ACCESS_BIOMETRIC/' \
    -e 's/permission.VIBRATE/permission.GET_NETWORK_INFO/' "$work/app/entry/src/main/module.json5"
  cp "$src/../peripherals/Index.ets" "$work/app/entry/src/main/ets/pages/"
fi
if [[ ${HAPTIC_PRESETS:-0} == 1 ]]; then
  [[ ${CAMERA_LIST:-0} == 0 && ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  cp "$src/../haptic/Index.ets" "$work/app/entry/src/main/ets/pages/"
fi
if [[ ${CAMERA_LIST:-0} == 1 ]]; then
  [[ ${WITH_BLE:-0} == 0 && ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  if [[ ${CAMERA_PREVIEW:-0} == 1 ]]; then
    main="$work/app/entry/src/main"
    cp "$src/../camera/SurfaceCheck.ets" "$main/ets/pages/"
    cp "$src/../camera/Preview.ets" "$main/ets/pages/Index.ets"
    python3 - "$main" <<'PYTHON'
import pathlib, sys, json
main = pathlib.Path(sys.argv[1])
manifest = main/'module.json5'
data = json.loads(manifest.read_text())
data['module']['requestPermissions'] = [dict(name='ohos.permission.CAMERA', reason='$string:preview_reason',
    usedScene=dict(abilities=['EntryAbility'], when='inuse'))]
manifest.write_text(json.dumps(data))
(main/'resources/base/element/string.json').write_text(json.dumps({'string': [
    dict(name='preview_reason', value='前台测试前后摄预览，只统计帧数和时间戳，不保存图像。')]}))
PYTHON
  else
    cp "$src/../camera/Index.ets" "$work/app/entry/src/main/ets/pages/"
  fi
fi
if [[ ${WITH_BLE:-0} == 1 ]]; then
  [[ ${WITH_VULKAN:-0} == 0 && -z ${VIDEO_CLIP:-} ]] || exit 2
  python3 "$src/../ble/prepare.py" "$work/app/entry/src/main"
fi
if [[ ${WITH_VULKAN:-0} == 1 ]]; then
  bash "$src/../graphics/present/build.sh" "$work/app/entry"
fi
if [[ -n ${VIDEO_CLIP:-} ]]; then
  main="$work/app/entry/src/main"
  mkdir -p "$main/resources/rawfile"
  cp "$VIDEO_CLIP" "$main/resources/rawfile/avc.mp4"
  cp "$src/../video/Playback.ets" "$main/ets/pages/"
  python3 - "$main/resources/base/profile/main_pages.json" <<'PYTHON'
import json, pathlib, sys
path = pathlib.Path(sys.argv[1])
data = json.loads(path.read_text())
data['src'].append('pages/Playback')
path.write_text(json.dumps(data))
PYTHON
fi
cd "$work/app"
"$studio/tools/hvigor/bin/hvigorw" assembleHap --mode module -p module=entry@default -p product=default -p buildMode=debug --no-daemon --offline
hap="$work/app/entry/build/default/outputs/default/entry-default-unsigned.hap"
python3 "$src/check.py" "$hap"
echo "$hap"
