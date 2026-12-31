"""Prepare the foreground-only GNSS variant in DevProbe's disposable app copy."""
import json
from pathlib import Path
import shutil
import sys


def prepare(main):
    module = main/'module.json5'
    manifest = json.loads(module.read_text())
    manifest['module']['requestPermissions'] = [
        dict(name='ohos.permission.'+permission, reason='$string:gnss_reason',
             usedScene=dict(abilities=['EntryAbility'], when='inuse'))
        for permission in ['APPROXIMATELY_LOCATION', 'LOCATION']
    ]
    module.write_text(json.dumps(manifest))
    (main/'resources/base/element/string.json').write_text(json.dumps({
        'string': [dict(name='gnss_reason', value='前台测试卫星定位 30 秒，仅统计卫星及定位回调数量。')]}))
    (main/'resources/base/profile/main_pages.json').write_text(json.dumps({'src': ['pages/Index']}))
    shutil.copyfile(Path(__file__).with_name('Gnss.ets'), main/'ets/pages/Index.ets')


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
