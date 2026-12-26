"""Report verified factory declarations. No dlopen, TEE access or credentials."""
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree
from ..storage_stage import verify

HAT = 'aidl::android::hardware::keymaster::HardwareAuthToken const&'
AIDL = 'android.hardware.biometrics.fingerprint-V3-ndk.so'
EXT = 'com.google.hardware.biometrics.fingerprint.fingerprint-ext-V1-ndk.so'
VENDOR = 'libvendor.goodix.hardware.biometrics.fingerprint@2.1.so'

# These are exported interface declarations, not a list of methods to invoke.
CHECKS = {
    AIDL: {
        'BpFingerprint::createSession': ('int, int, ', 'ISessionCallback>', 'ISession>*'),
        'BpSession::generateChallenge': ('()',),
        'BpSessionCallback::onChallengeGenerated': ('(long)',),
        'BpSession::revokeChallenge': ('(long)',),
        'BpSession::enroll': (HAT, 'ICancellationSignal>*'),
        'BpSession::resetLockout': (HAT,),
        'BpSession::authenticate': ('(long, ', 'ICancellationSignal>*'),
        'BpSessionCallback::onEnrollmentProgress': ('(int, int)',),
        'BpSessionCallback::onAuthenticationSucceeded': ('(int, '+HAT+')',),
    },
    EXT: {'BpFingerprintExt::onPreEnroll': ('ICalibrationCallback> const&)',)},
    VENDOR: {'BpHwGoodixFingerprintDaemon::sendCommand': ('(int, ', 'hidl_vec<signed char> const&',)},
    'libgf_hal.so': {
        'GoodixFingerprintEngine::enroll': ('('+HAT+', int)',),
        'GoodixFingerprintEngine::authenticate': ('(long, int)',),
        'GoodixFingerprintEngine::resetLockout': ('('+HAT+')',),
    },
}


def inspect(root, nm):
    files = verify(root)
    manifest = ElementTree.fromstring(files['private/fingerprint-goodix.xml'])
    instances = [(x.get('format'), x.findtext('name'), x.findtext('version'), x.findtext('fqname'))
                 for x in manifest.findall('hal')]
    if instances != [('aidl', 'android.hardware.biometrics.fingerprint', '3', 'IFingerprint/default')]:
        raise ValueError('unexpected VINTF registration')
    props = files['private/build.prop'].splitlines()
    if b'ro.vendor.fingerprint.ta.name=g7.app' not in props or not files['private/g7.app']:
        raise ValueError('unexpected TA selection')
    print('CP3A IFingerprint/default AIDL V3, g7.app selected in build.prop')
    for name, required in CHECKS.items():
        exports = subprocess.check_output([nm, '-DC', '--defined-only', '-'],
                                          input=files['private/'+name]).decode().splitlines()
        for method, signature in required.items():
            methods = [s for s in exports if '::'+method+'(' in s]
            if len(methods) != 1 or not all(token in methods[0] for token in signature):
                raise ValueError('unexpected declaration of '+method)
            print(methods[0].split(maxsplit=2)[2])
        candidates = [s for s in exports if re.search(
            r'OHOS::HDI::(FingerprintAuth|UserAuth)::|::(OnRegisterFinish|GetExecutorInfo|AddExecutor)\(', s)]
        if candidates:
            raise ValueError('additional HDI-like exports need manual review: '+name)
    print('No UserIAM executor interface in the four checked factory export tables.')


if __name__ == '__main__':
    inspect(Path(sys.argv[1]), Path(sys.argv[2]))
