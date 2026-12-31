"""Prepare only the temporary, standalone BLE variant of DevProbe."""
import json
from pathlib import Path
import shutil
import sys

main = Path(sys.argv[1])
manifest = main/'module.json5'
data = json.loads(manifest.read_text())
data['module']['requestPermissions'] = [dict(name='ohos.permission.ACCESS_BLUETOOTH',
    reason='$string:ble_reason', usedScene=dict(abilities=['EntryAbility'], when='inuse'))]
manifest.write_text(json.dumps(data))
(main/'resources/base/element/string.json').write_text(json.dumps({
    'string': [dict(name='ble_reason', value='统计附近蓝牙广播数量，验证扫描与停止功能')]}))
shutil.copyfile(Path(__file__).with_name('Scan.ets'), main/'ets/pages/Index.ets')
profile = main.parents[2]/'build-profile.json5'
project = json.loads(profile.read_text())
project['app']['products'][0]['compatibleSdkVersion'] = 15
profile.write_text(json.dumps(project))
(main/'resources/base/profile/main_pages.json').write_text(json.dumps({'src': ['pages/Index']}))
