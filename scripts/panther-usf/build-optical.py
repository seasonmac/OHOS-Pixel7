"""Build only the two optical channel changes against the 0051 service."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def adapt(src):
    if hashlib.sha256(src).hexdigest() != '14d6b1c5316b95f0fbfd83d862e6e8d0b51fae52b9c4a4f703a3c9e8e93e91e8':
        raise ValueError('unexpected panther HDI source')
    text = src.decode().replace('\r\n', '\n')
    def before(anchor, code):
        nonlocal text
        if text.count(anchor) != 1:
            raise ValueError(anchor)
        text = text.replace(anchor, code + anchor)
    before('    {6, SENSOR_TYPE_ID_MAGNETIC_FIELD}', """
    {9, SENSOR_TYPE_ID_AMBIENT_LIGHT},
    {3, SENSOR_TYPE_ID_PROXIMITY},
""")
    before('    {"MMC56X3X', """
    {"TMD37193 Light", "ams", "", "", 5, 5, 160000.F, 0.01F, 0, 100000000, 1000000000, -1, 1, 0},
    {"TMD37193 Proximity", "ams", "", "", 12, 12, 5.F, 5.F, 0, 100000000, 1000000000, -1, 1, 0},
""")
    before('            event.data =', """            if (channel.usf == 3) {
                event.mode = SENSOR_ON_CHANGE;
                event.dataLen = sizeof(float);
            }
""")
    before('        pending = c.usf;', """        // A change-only initial event may arrive before StartSampling returns.
        if (op == Command::ENABLE) c.enabled = true;
""")
    before('            shutdown(connection', '            if (op == Command::ENABLE) c.enabled = false;\n')
    before('        if (result) return ERR_NO_INIT;', '        if (result && op == Command::ENABLE) c.enabled = false;\n')
    return text


def build(root):
    root = root.resolve()
    os.chdir(root/'out/panther')
    work = HERE.relative_to(Path.cwd())
    (work/"lib.unstripped"/work).mkdir(parents=True, exist_ok=True)
    src = Path('../../base/sensors/sensor/services/hdi_connection/hardware/src/hdi_service_impl.cpp')
    (work/'hdi_service_impl.cpp').write_text(adapt(src.read_bytes()))
    base = Path('obj/base/sensors/sensor/services/libsensor_service.ninja').read_text()
    rules = Path('toolchain.ninja').read_text()
    spec = f'builddir = {work}\n'
    for rule in ['cxx', 'solink']:
        section = rules.split('rule '+rule+'\n',1)[1].split('\nrule ',1)[0]
        spec += 'rule '+rule+'\n' + re.sub(r'  pool = .*\n', '', section+'\n').replace('/usr/bin/ccache ', '')
    spec += base.split('build obj/')[0]
    lib = 'libsensor_service.z.so'
    deps, flags = base.split(': solink ',1)[1].split('\n',1)
    deps = deps.split(' |')[0].split()
    old, = [d for d in deps if d.endswith('/hdi_service_impl.o')]
    deps[deps.index(old)] = str(work/'hdi_service_impl.o')
    spec += f'build {work}/hdi_service_impl.o: cxx {work}/hdi_service_impl.cpp\n  source_file_part = hdi_service_impl.cpp\n  source_name_part = hdi_service_impl\n'
    spec += f'build {work}/{lib}: solink ' + ' '.join(deps) + '\n'
    spec += flags.replace('output_dir = sensors/sensor','output_dir = '+str(work)).replace(
        '-Wl,--thinlto-cache-dir=thinlto-cache', '-Wl,--thinlto-cache-dir='+str(work/'cache'))
    (work/'build.ninja').write_text(spec.replace('root_out_dir = .', 'root_out_dir = '+str(work)))
    os.environ['PATH'] = str(root/'prebuilts/python/linux-x86/current/bin')+':'+os.environ['PATH']
    subprocess.run([root/'prebuilts/build-tools/linux-x86/bin/ninja', '-f', work/'build.ninja', work/lib], check=True)


if __name__ == '__main__':
    build(Path(sys.argv[1]))
