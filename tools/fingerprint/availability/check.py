"""Verify the exact HAP scope before signing or deployment."""
import json
from pathlib import Path
import sys
import zipfile


def check(path):
    with zipfile.ZipFile(path) as hap:
        names = hap.namelist()
        if hap.testzip() or len(set(names)) != len(names):
            raise ValueError('corrupt or ambiguous HAP')
        manifest = json.loads(hap.read('module.json'))
        app, module = manifest['app'], manifest['module']
        if (app['bundleName'] != 'org.panther.devprobe' or app['debug'] is not True or
                app['compileSdkType'] != 'OpenHarmony' or app['targetAPIVersion'] != 23 or
                module['mainElement'] != 'EntryAbility' or
                [a['name'] for a in module['abilities']] != ['EntryAbility'] or
                [p['name'] for p in module['requestPermissions']] != ['ohos.permission.ACCESS_BIOMETRIC']):
            raise ValueError('unexpected HAP identity, API or permissions')
        if any(x.endswith('.so') for x in names) or [x for x in names if x.endswith('.abc')] != ['ets/modules.abc']:
            raise ValueError('unexpected executable payload')
        abc = hap.read('ets/modules.abc')
        for field in (b'getAvailableStatus', b'PantherIAM', b'pinControl', b'fpATL1', b'fpATL2', b'fpATL3', b'fpATL4'):
            if field not in abc:
                raise ValueError('missing field '+field.decode())
        for field in (b'getAuthInstance', b'getUserAuthInstance', b'getAuthenticator', b'getAuthLockState',
                      b'getEnrolledState', b'OH_UserAuth', b'getCredential', b'getUserId'):
            if field in abc:
                raise ValueError('unexpected API '+field.decode())


if __name__ == '__main__':
    check(Path(sys.argv[1]))
    print('IAM_STATUS_ONLY_HAP_CHECKED')
