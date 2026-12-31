"""Offline integration check with actual HDI-generated headers and image libraries."""
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TRIO = ROOT/'out/trio2'
SDK = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
TOOLS = SDK/'llvm/bin'


class HdiPropertyProbe(unittest.TestCase):
    def test_real_system_proxy_and_executor_abi(self):
        inputs = (
            TOOLS/'clang++',
            Path(os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs')),
            Path(os.getenv('SYSTEM_IMG', ROOT/'out/p2-meta/images/system.img')),
            Path(os.getenv('FP_OHOS_HEADERS', ROOT/'out/p1-preset/live/ohos')),
            Path(os.getenv('FP_HDI_GEN', TRIO/'reference/out/panther/gen/drivers/interface/fingerprint_auth')),
            TRIO/'cp3a-fp/SHA256SUMS',
        )
        for path in inputs:
            if not path.exists():
                self.skipTest(f'needs local build input {path.name}')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'hdi'
            subprocess.run(['bash', 'tools/fingerprint/hdi/build.sh', TRIO, work],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            probe = work/'fp-hdi'

            def inspect(binary, *args):
                return subprocess.check_output([TOOLS/binary, *args, probe], text=True)

            self.assertIn('AArch64', inspect('llvm-readelf', '-h'))
            needed = re.findall(r'Shared library: \[(.*?)\]', inspect('llvm-readelf', '-d'))
            self.assertEqual(set(needed), {'libfingerprint_auth_proxy_2.0.z.so', 'libhdi.z.so',
                                           'libutils.z.so', 'libc++.so', 'libc.so'})
            imports = inspect('llvm-nm', '-DC', '--undefined-only')
            self.assertIn('IServiceManager::Get()', imports)
            self.assertIn('IFingerprintAuthInterface::Get(std::__h::basic_string', imports)
            self.assertNotIn('std::__n1::', imports)
            self.assertNotIn('RegisterService', imports)
            defined = inspect('llvm-nm', '-C', '--defined-only')
            self.assertIn('SensorProperties::GetProperty(std::__h::vector', defined)
            self.assertIn('read_property(OHOS::HDI::FingerprintAuth::V2_0::IAllInOneExecutor&)', defined)
            self.assertIn('panther_read_sensor_info', defined)
            self.assertNotIn('FingerprintAuthInterfaceImplGetInstance', defined)
            # No system-link libraries in the Android child runtime.
            with tarfile.open(work/'storage.tar') as tar:
                items = set(tar.getnames())
                self.assertEqual({n for n in items if not n.endswith('.so')},
                                 {'goodix-display', 'fp-display', 'SHA256SUMS', 'linker64'})
                self.assertIn('libgf_hal.so', items)
                self.assertFalse(items & {'libfingerprint_auth_proxy_2.0.z.so', 'libhdi.z.so', 'libutils.z.so'})

    def test_private_factory_and_late_ipc_linkage(self):
        for path in (TOOLS/'clang++', TRIO/'cp3a-fp/SHA256SUMS',
                     Path(os.getenv('FP_DRIVER_HEADERS', TRIO/'driver-ref')),
                     Path(os.getenv('FP_OHOS_HEADERS', ROOT/'out/p1-preset/live/ohos')),
                     Path(os.getenv('FP_HDI_GEN', TRIO/'reference/out/panther/gen/drivers/interface/fingerprint_auth')),
                     Path(os.getenv('SYSTEM_IMG', ROOT/'out/p2-meta/images/system.img')),
                     Path(os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'))):
            if not path.exists():
                self.skipTest(f'needs local build input {path.name}')

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'bind'
            subprocess.run(['bash', 'tools/fingerprint/hdi/build-pair.sh', TRIO, work],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            bootstrap = work/'fp-bind'
            service = work/'panther-service.so'
            dispatch = work/'panther-dispatch.so'

            def elf(file, *args):
                return subprocess.check_output([TOOLS/'llvm-readelf', '--wide', *args, file], text=True)

            def needed(file):
                return set(re.findall(r'Shared library: \[(.*?)\]', elf(file, '-d')))

            self.assertEqual(needed(bootstrap), {'libc.so'})
            self.assertEqual(needed(service), {'libc.so', 'libc++.so', 'libutils.z.so'})
            self.assertEqual(needed(dispatch), needed(service) | {
                'libipc_single.z.so', 'libhdf_ipc_adapter.z.so', 'libhdf_utils.z.so'})
            self.assertIn('Library soname: [libfingerprint_auth_interface_service_2.0.z.so]',
                          elf(service, '-d'))
            for name in ('FingerprintAuthInterfaceImplGetInstance', 'PreparePantherSensor', 'PantherSensorStage'):
                self.assertIn(name, elf(service, '--dyn-syms'))
            # The UID 1115 factory has no HAL launch, mount or IPC driver.
            host = work/'panther-host.so'
            launcher = work/'fp-host'
            self.assertEqual(needed(host), needed(service))
            self.assertEqual(needed(launcher), {'libc.so'})
            host_symbols = elf(host, '--dyn-syms')
            for name in ('getgroups', 'getsockopt', 'getppid', 'recv', 'PreparePantherSensor'):
                self.assertIn(name, host_symbols)
            for name in ('panther_read_sensor_info', 'fork', 'execve', 'mount', 'socketpair'):
                self.assertNotIn(name, host_symbols)
            for name in ('setuid', 'setgid', 'setgroups', 'prctl', 'socketpair', 'shutdown', 'openat', 'unshare'):
                self.assertIn(name, elf(launcher, '--dyn-syms'))
            symbols = elf(dispatch, '--dyn-syms')
            for name in ('DispatchPantherProperty', 'ReadRemoteObject', 'ParcelToSbuf', 'HdfSbufRecycle'):
                self.assertIn(name, symbols)
            self.assertNotIn('fork', symbols)
            self.assertNotIn('panther_read_sensor_info', symbols)
            self.assertNotIn('IServiceManager', symbols)
            # The generated static marshaller used via dlsym must be in
            # the real client proxy, not in a locally invented implementation.
            proxy = work/'link/libfingerprint_auth_proxy_2.0.z.so'
            functions = subprocess.check_output([TOOLS/'llvm-nm', '-D', '--defined-only', proxy], text=True)
            names = [line.split()[-1] for line in functions.splitlines() if '12GetProperty_' in line]
            self.assertEqual(len(names), 1)
            self.assertIn(names[0].encode() + b'\0', dispatch.read_bytes())
            for name in ('/vendor/lib64/libfingerprint_auth_driver.z.so',
                         '/vendor/lib64/libfingerprint_auth_stub_2.0.z.so'):
                self.assertIn(name.encode() + b'\0', dispatch.read_bytes())

            # Only the child executables and DSOs may initialize IPC.
            self.assertEqual(needed(work/'fp-pair'), {'libc.so'})
            pair_server = elf(work/'panther-pair-dispatch.so', '--dyn-syms')
            pair_host = elf(work/'panther-pair-host.so', '--dyn-syms')
            pair_client = elf(work/'fp-client', '--dyn-syms')
            for symbols in (pair_server, pair_host):
                self.assertIn('GetCallingUid', symbols)
                self.assertIn('GetCallingPid', symbols)
                self.assertNotIn('GetContextObject', symbols)
                self.assertNotIn('RegisterService', symbols)
            for name in ('SetContextObject', 'JoinWorkThread', 'ParcelToSbuf'):
                self.assertIn(name, pair_server)
            for name in ('GetContextObject', 'GetVersion_', 'GetExecutorList_'):
                self.assertIn(name, pair_client)
            for name in ('SetContextObject', 'RegisterService', 'Authenticate', 'Enroll'):
                self.assertNotIn(name, pair_client)
            callbacks = subprocess.check_output([TOOLS/'llvm-nm', '-C', '--defined-only',
                                                 work/'fp-client'], text=True)
            self.assertIn('Watch::OnRemoteDied', callbacks)
            self.assertIn(b'fp_repeat_endpoint=1 fp_repeat_property=1', (work/'fp-client').read_bytes())
            self.assertIn(b'fp_executor_info=unsupported', (work/'panther-pair-host.so').read_bytes())
            self.assertNotIn(b'fp_executor_info=unsupported', (work/'fp-client').read_bytes())

    def test_pair_telemetry_rejects_incomplete_or_contradictory_identity(self):
        from tools.fingerprint.hdi.check_pair import validate
        for bad in ('', 'fp_server_pid=52 uid=1115\nfp_client_pid=52 uid=1000 version_rc=0 version=2.0',
                    'fp_server_pid=52 uid=1115\nfp_client_pid=4 uid=1000 version_rc=0 version=2.0\n'
                    'fp_property_uid=1115 fp_property_pid=52\nFP_BINDER_PAIR_OK'):
            with self.assertRaises(ValueError):
                validate(bad)

    def test_recorded_binder_pair(self):
        from tools.fingerprint.hdi.check_pair import validate
        path = TRIO/'fp-pair02/display.log'
        if not path.is_file():
            self.skipTest('needs recorded device pair log')
        log = path.read_text()
        validate(log, legacy=True)
        with self.assertRaises(ValueError):
            validate(log)
        for invalid in (log.replace('fp_property_uid=1000', 'fp_property_uid=1115'),
                        log.replace('executor_deaths=1', 'executor_deaths=0'),
                        log + '\nfp_driver_call=0 sender_uid=0 sender_pid=1\n',
                        log.replace('sensorInfo=', '', 1)):
            with self.assertRaises(ValueError):
                validate(invalid, legacy=True)

    def test_recorded_repeat_enumeration(self):
        from tools.fingerprint.hdi.check_pair import validate
        path = TRIO/'fp-pair03/display.log'
        if not path.is_file():
            self.skipTest('needs repeated enumeration log from device')
        log = path.read_text()
        validate(log)
        for invalid in (re.sub(r'fp_remote_info_rc=-?\d+', 'fp_remote_info_rc=0', log),
                        log.replace('fp_info_uid=1000', 'fp_info_uid=1115'),
                        log.replace('fp_property_uid=1000', 'fp_property_uid=1115', 1),
                        log.replace('fp_repeat_endpoint=1', 'fp_repeat_endpoint=0'),
                        log.replace('fp_repeat_property=1', 'fp_repeat_property=0'),
                        log.replace('list_rc=0 stage=4', '')):
            with self.assertRaises(ValueError):
                validate(invalid)

    def test_iam_public_version_calls_only(self):
        for item in (TOOLS/'clang++', Path(os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs')),
                     Path(os.getenv('FP_OHOS_HEADERS', ROOT/'out/p1-preset/live/ohos')),
                     Path(os.getenv('FP_HDI_GEN', TRIO/'reference/out/panther/gen/drivers/interface/fingerprint_auth')),
                     Path(os.getenv('SYSTEM_IMG', ROOT/'out/p2-meta/images/system.img'))):
            if not item.exists():
                self.skipTest(f'needs local build input {item.name}')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'iam'
            subprocess.run(['bash', 'tools/fingerprint/hdi/build-iam.sh', TRIO, work],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            imports = subprocess.check_output([TOOLS/'llvm-nm', '-DC', '--undefined-only',
                                               work/'fp-iam'], text=True)
            self.assertIn('IServiceManager::Get()', imports)
            methods = re.findall(r'::(\w+AuthInterfaceProxy)::(\w+)\(', imports)
            self.assertCountEqual(methods, [(name+'AuthInterfaceProxy', 'GetVersion_')
                                            for name in ('Pin', 'User', 'Fingerprint')])
            for operation in ('AddExecutor', 'GetExecutorList', 'Enroll', 'GetSignedExecutorInfo',
                              'BeginAuthentication', 'GetCredential', 'GetAvailableStatus'):
                self.assertNotIn(operation, imports)

    def test_cp3a_actual_token_and_extension_contracts(self):
        from tools.fingerprint.storage_stage import verify
        if not (TRIO/'cp3a-fp/SHA256SUMS').exists() or not (TOOLS/'llvm-nm').exists():
            self.skipTest('needs verified factory extraction and NDK tools')
        files = verify(TRIO)

        def exports(name):
            return subprocess.check_output([TOOLS/'llvm-nm', '-DC', '--defined-only', '-'],
                                           input=files['private/'+name]).decode()

        api = exports('android.hardware.biometrics.fingerprint-V3-ndk.so')
        token = 'aidl::android::hardware::keymaster::HardwareAuthToken const&'
        self.assertIn('::BpSession::enroll('+token+', ', api)
        self.assertIn('::BpSessionCallback::onAuthenticationSucceeded(int, '+token+')', api)
        self.assertIn('::GoodixFingerprintEngine::enroll('+token+', int)', exports('libgf_hal.so'))
        extension = exports('com.google.hardware.biometrics.fingerprint.fingerprint-ext-V1-ndk.so')
        pre = [line for line in extension.splitlines() if '::BpFingerprintExt::onPreEnroll(' in line]
        self.assertEqual(len(pre), 1)
        self.assertIn('::ICalibrationCallback>', pre[0])
        self.assertNotIn('HardwareAuthToken', pre[0])
