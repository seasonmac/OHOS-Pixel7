import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools.fingerprint.availability.check import check


class AvailabilityScope(unittest.TestCase):
    def test_only_status_queries(self):
        api = b'getAvailableStatus PantherIAM pinControl fpATL1 fpATL2 fpATL3 fpATL4'
        with tempfile.TemporaryDirectory() as root:
            hap = Path(root)/'status.hap'
            for extra, code, native in [(False, api, False), (True, api, False),
                                        (False, api+b' getUserAuthInstance', False),
                                        (False, api, True), (False, api[:-1], False)]:
                with self.subTest(extra=extra, code=code, native=native):
                    permissions = [{'name': 'ohos.permission.ACCESS_BIOMETRIC'}]
                    if extra:
                        permissions.append({'name': 'ohos.permission.INTERNET'})
                    manifest = {
                        'app': dict(bundleName='org.panther.devprobe', debug=True,
                                    compileSdkType='OpenHarmony', targetAPIVersion=23),
                        'module': dict(mainElement='EntryAbility', abilities=[{'name': 'EntryAbility'}],
                                       requestPermissions=permissions),
                    }
                    with zipfile.ZipFile(hap, 'w') as archive:
                        archive.writestr('module.json', json.dumps(manifest))
                        archive.writestr('ets/modules.abc', code)
                        if native:
                            archive.writestr('libs/arm64-v8a/libunexpected.so', b'')
                    if extra or native or code != api:
                        with self.assertRaises(ValueError):
                            check(hap)
                    else:
                        check(hap)
