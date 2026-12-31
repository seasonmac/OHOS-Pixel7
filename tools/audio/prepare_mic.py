"""Prepare only the temporary, standalone microphone variant of DevProbe."""
import json
from pathlib import Path
import shutil
import sys

main = Path(sys.argv[1])
manifest = main/'module.json5'
data = json.loads(manifest.read_text())
data['module']['requestPermissions'] = [dict(name='ohos.permission.MICROPHONE',
    reason='$string:mic_reason', usedScene=dict(abilities=['EntryAbility'], when='inuse'))]
manifest.write_text(json.dumps(data))
(main/'resources/base/element/string.json').write_text(json.dumps({
    'string': [dict(name='mic_reason', value='手动测试三秒麦克风输入，仅统计帧数与电平')]}))
shutil.copyfile(Path(__file__).with_name('Microphone.ets'), main/'ets/pages/Index.ets')
profile = main.parents[2]/'build-profile.json5'
project = json.loads(profile.read_text())
project['app']['products'][0]['compatibleSdkVersion'] = 15
profile.write_text(json.dumps(project))
(main/'resources/base/profile/main_pages.json').write_text(json.dumps({'src': ['pages/Index']}))
