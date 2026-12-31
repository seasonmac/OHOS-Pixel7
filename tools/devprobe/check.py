"""Check the debug HAP before doing any work on the device."""
import json
import os
from pathlib import Path
import sys
import zipfile

BUNDLE = 'org.panther.devprobe'


def check(path):
    expected = (['ohos.permission.ACCESS_BLUETOOTH'] if os.environ.get('WITH_BLE') == '1'
                else ['ohos.permission.GYROSCOPE', 'ohos.permission.VIBRATE'])
    if os.environ.get('WITH_NETWORK') == '1':
        expected = ['ohos.permission.INTERNET', 'ohos.permission.GET_NETWORK_INFO']
    if os.environ.get('WITH_MIC') == '1':
        expected = ['ohos.permission.MICROPHONE']
    if os.environ.get('PERIPHERAL_STATUS') == '1':
        expected = ['ohos.permission.ACCESS_BIOMETRIC', 'ohos.permission.GET_NETWORK_INFO']
    if os.environ.get('IJK_LOOPBACK') == '1':
        expected = ['ohos.permission.INTERNET']
    if os.environ.get('WITH_SPEAKER') == '1':
        expected = []
    if os.environ.get('WITH_GNSS') == '1':
        expected = ['ohos.permission.APPROXIMATELY_LOCATION', 'ohos.permission.LOCATION']
    if os.environ.get('WITH_USERIAM') == '1':
        expected = ['ohos.permission.ACCESS_BIOMETRIC']
    if os.environ.get('CAMERA_PREVIEW') == '1':
        expected = ['ohos.permission.CAMERA']
    with zipfile.ZipFile(path) as hap:
        names = hap.namelist()
        if len(names) != len(set(names)) or hap.testzip() is not None:
            raise ValueError('Invalid HAP archive')
        manifest = json.loads(hap.read('module.json'))
        app = manifest['app']
        module = manifest['module']
        if app['bundleName'] != BUNDLE or app['debug'] is not True:
            raise ValueError('Expected DevProbe debug HAP')
        if app['compileSdkType'] != 'OpenHarmony' or app['targetAPIVersion'] != 23:
            raise ValueError('Unexpected SDK')
        if module['mainElement'] != 'EntryAbility' or [x['name'] for x in module.get('requestPermissions', [])] != expected:
            raise ValueError('Unexpected ability or permissions')
        if not hap.read('ets/modules.abc') or not hap.read('ets/sourceMaps.map'):
            raise ValueError('Missing ArkTS code or source maps')
    print(f'{BUNDLE}: debug, OpenHarmony API 23, permissions {expected}')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
