"""Host checks against the CP3A factory library and generated OHOS 7.0 type."""
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from tools.fingerprint.static_config import observed_type
from tools.fingerprint.storage_stage import GOODIX, START, select, verify

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT/'out/trio2'
GEN = INPUT/'reference/out/panther/gen/drivers/interface/fingerprint_auth'


class DisplayProperty(unittest.TestCase):
    def test_only_vendor_display_dependencies(self):
        if not (INPUT/'cp3a-fp/SHA256SUMS').is_file():
            self.skipTest('requires CP3A extraction')
        files = select(verify(INPUT), 'display')
        self.assertTrue({'linker64', 'libgf_hal.so', 'fp_utils.so'} <= set(files))
        self.assertTrue(all(k == 'linker64' or k.endswith('.so') for k in files))
        self.assertFalse({*START, GOODIX, 'g7.app'} & set(files))

    def test_native_property_with_observed_selector(self):
        if not (GEN/'v2_0/fingerprint_auth_types.h').is_file():
            self.skipTest('requires generated OHOS fingerprint HDI and local factory inputs')
        logs = sorted(INPUT.glob('storage-init.*/live.log'))
        logs = [path.read_text() for path in logs if (path.parent/'static_config.log').is_file()]
        if not logs:
            self.skipTest('needs an observed CP3A selector')
        selector = observed_type(logs[-1])
        self.assertIn('HAL_INIT_OK', logs[-1].splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'query'
            subprocess.run(['bash', 'tools/fingerprint/build-display.sh', INPUT, work],
                           cwd=ROOT, capture_output=True, check=True)
            with tarfile.open(work/'storage.tar') as archive:
                self.assertEqual(set(archive.getnames()), set(select(verify(INPUT), 'display')) |
                                 {'goodix-display', 'fp-display', 'SHA256SUMS'})
            source = work/'test.cpp'
            source.write_text(r"""
#include "display_property.h"
#include <cstdlib>
#include <iostream>
int main(int argc, char **argv) {
    if (argc != 2) return 1;
    using namespace panther;
    fp::Property p{};
    int type = std::atoi(argv[1]);
    if (!DisplayProperty(type, {fp::SENSOR_INFO}, p)) return 2;
    std::cout << p.sensorInfo;
    if (DisplayProperty(type, {fp::SENSOR_INFO, fp::REMAIN_ATTEMPTS}, p) ||
        !p.sensorInfo.empty() || DisplayProperty(type, {}, p) ||
        DisplayProperty(type, {fp::AUTH_SUB_TYPE}, p) ||
        DisplayProperty(-1, {fp::SENSOR_INFO}, p)) return 3;
}
""")
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', work,
                            '-I', GEN, '-I', ROOT/'tools/fingerprint', source, '-o', work/'test'],
                           check=True)
            info = json.loads(subprocess.check_output([work/'test', str(selector)]))
            self.assertEqual(info, dict(sensorType='UNDER_SCREEN_SENSOR',
                                        udSensorCenterXInThousandth=500,
                                        udSensorCenterYInThousandth=713.75, udSensorRadiusInPx=100))
