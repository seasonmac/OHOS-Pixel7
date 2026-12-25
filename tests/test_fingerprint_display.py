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
            self.assertTrue((work/'libpanther_sensor_info.a').is_file())
            self.run_transport(work, selector)
            source = work/'property.cpp'
            source.write_text(r"""
#include "display_property_internal.h"
#include "display_property.h"
#include <cassert>
#include <cstdlib>
#include <iostream>
int main(int argc, char **argv) {
    using namespace panther;
    assert(argc == 2);
    assert(SensorInfoOnly({fp::SENSOR_INFO}));
    assert(!SensorInfoOnly({fp::SENSOR_INFO, fp::REMAIN_ATTEMPTS}));
    assert(!SensorInfoOnly({fp::SENSOR_INFO, fp::SENSOR_INFO}));
    assert(!SensorInfoOnly({}));
    assert(!SensorInfoOnly({fp::AUTH_SUB_TYPE}));
    panther_sensor_info info{};
    assert(assign_display_geometry(std::atoi(argv[1]), &info) == 0);
    fp::Property property{};
    property.sensorInfo = info.sensor_info;
    std::cout << property.sensorInfo;
    assert(assign_display_geometry(-1, &info) != 0);
    assert(info.selector == -1 && info.sensor_info[0] == 0);
}
""")
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', work,
                            '-I', GEN, '-I', ROOT/'tools/fingerprint', source, '-o', work/'property'],
                           check=True)
            info = json.loads(subprocess.check_output([work/'property', str(selector)]))
            self.assertEqual(info, dict(sensorType='UNDER_SCREEN_SENSOR',
                                        udSensorCenterXInThousandth=500,
                                        udSensorCenterYInThousandth=713.75, udSensorRadiusInPx=100))

    def run_transport(self, work, *args):
        binary = work/'transport'
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-I', ROOT/'tools/fingerprint',
                        ROOT/'tests/test_fingerprint_display_transport.c', '-o', binary], check=True)
        subprocess.run([binary, *map(str, args)], check=True, timeout=5)

    def test_transport_failure_without_factory_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_transport(Path(tmp))

    def test_panel_readback_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'panel.cpp'
            source.write_text(r"""
#include "panel_reader.h"
#include <cassert>
int main() {
    uint32_t value;
    assert(!panel_parse("On: 1080x2400@90\n", 1, &value) && value == 90);
    assert(!panel_parse("0\n", 0, &value) && !value);
    assert(panel_parse("Off\n", 1, &value));
    assert(panel_parse("On: 1080x2400@\n", 1, &value));
    assert(panel_parse("0 garbage\n", 0, &value));
    assert(panel_parse("-1\n", 0, &value));
    assert(panel_parse("4294967296\n", 0, &value));
    assert(panel_read("/dev/null", 0, &value));
}
""")
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I',
                            ROOT/'tools/fingerprint', source, '-o', Path(tmp)/'panel'], check=True)
            subprocess.run([Path(tmp)/'panel'], check=True)

    def test_panel_query_real_hal(self):
        if not ((INPUT/'cp3a-fp/SHA256SUMS').is_file() and
                (GEN/'v2_0/fingerprint_auth_types.h').is_file()):
            self.skipTest('requires CP3A factory extraction and generated HDI')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'panel'
            subprocess.run(['bash', 'tools/fingerprint/build-display.sh', INPUT, work, 'panel'],
                           cwd=ROOT, check=True, capture_output=True)
            with tarfile.open(work/'storage.tar') as stage:
                self.assertEqual(set(stage.getnames()), set(select(verify(INPUT), 'display')) |
                                 {'goodix-display', 'fp-display', 'SHA256SUMS'})
            helper = (work/'goodix-display').read_bytes()
            for method in (b'getDisplayRefreshRateEv', b'getDisplayHbmModeEv', b'getDisplayOpRateEv'):
                self.assertIn(method, helper)
            for name in (b'/sys/class/backlight/panel0-backlight/state',
                         b'/sys/class/backlight/panel0-backlight/hbm_mode',
                         b'/sys/devices/platform/exynos-drm/primary-panel/op_hz'):
                self.assertIn(name, helper)
                self.assertIn(name, (work/'query.o').read_bytes())
            self.assertNotIn(b'local_hbm_mode', (work/'query.o').read_bytes())
