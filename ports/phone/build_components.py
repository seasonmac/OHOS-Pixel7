#!/usr/bin/env python3
"""Recompile device translation units using this build's GN rules and dependencies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
VK = HERE.parents[1]/'performance/panther/native-vk'
RS = 'graphic/graphic_2d/rosen/modules/render_service/'
F = 'multimedia/av_codec/services/engine/codec/video/fcodec/fcodec'
A = 'multimedia/audio_framework/services/audio_service/audio_process_service'
S = 'arkui/ace_engine/frameworks/core/components_ng/pattern/slider/ace_core_components_slider_pattern_ng_ohos'
LINK = {'rs': RS+'librender_service', 'audio': A, 'fcodec': F,
        'slider':'arkui/ace_engine/adapter/ohos/build/arkui_slider'}


def check(text, sha, path):
    if hashlib.sha256(text.encode()).hexdigest() != sha:
        raise ValueError('source mismatch '+str(path))


def prepare(work, tree):
    display = tree/'device/qemu/common/virt_full/hardware/display/src/display_device'
    (work/'composer').mkdir()
    for source in display.iterdir():
        if source.suffix in ('.h','.cpp'):
            shutil.copyfile(source,work/'composer'/source.name)
    for group in ('rs','fcodec','audio','slider','composer','allocator'):
        (work/group).mkdir(parents=True, exist_ok=True)
        for src in (HERE/group).glob('*.h'):
            shutil.copyfile(src, work/group/src.name)
    for src in (VK/'rs').glob('*.h'):
        shutil.copyfile(src, work/'rs'/src.name)
    # Keep the process service ABI consistent with the pinned audio headers.
    project = tree/'foundation/multimedia/audio_framework'
    server = Path('services/audio_service/server')
    baseline = work/'audio-source'
    for path in ('include/audio_service.h', 'include/renderer_in_server.h',
                 'src/audio_service.cpp','src/renderer_in_server.cpp','src/audio_process_in_server.cpp'):
        dst = baseline/server/path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(subprocess.check_output(['git','-C',project,'show','HEAD:'+str(server/path)]))
    patch = HERE.parents[1]/'patches/0042-finish-stream-check.patch'
    subprocess.run(['patch','-d',baseline,'-p1','-F0','-f','-i',patch], check=True)
    audio = baseline/server
    for path, sha in {
        'include/audio_service.h':'7b14ddfb2dccb9493db2bd7e519cb984aff2ec793bdb022bddd2b8e08a9c1a27',
        'include/renderer_in_server.h':'a1a50af74ca1e1fcfd981c95b2c7a04a312e03c98d14ee1e0cc3639e0a8c7374',
        'src/audio_service.cpp':'dac1c8286b2c39cd12115b6ed43b32fb2bb1b2772e9e871ea34db317d148d920',
    }.items():
        check((audio/path).read_text(),sha,path)
        shutil.copyfile(audio/path, work/'audio'/Path(path).name)
    mapping = json.loads((HERE/'sources.json').read_text())
    for dest, (source, old, new) in mapping.items():
        original = ((audio/'src/renderer_in_server.cpp') if dest=='audio/renderer_in_server.cpp'
                    else tree/source).read_text()
        check(original, old, source)
        dst = work/dest
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(original)
        # Include unmodified translation units that allocate patched classes (fcodec_api.cpp).
        if old != new:
            subprocess.run(['patch','-s','-F0','-f',dst, HERE/(dest+'.patch')],check=True)
        check(dst.read_text(), new, dest)
    return mapping


def ninja(name):
    return Path('obj/foundation/'+name+'.ninja').read_text()


def generate(work, mapping, group):
    wd = work/group
    if group in ('buffer_vdi','composer_vdi'):
        kind = group.split('_')[0]
        driver = 'allocator' if kind=='buffer' else 'composer'
        wd.mkdir(exist_ok=True)
        lib = 'libdisplay_'+kind+'_vendor'
        vdi = 'libdisplay_'+group+'_impl'
        source = ('../../device/qemu/common/virt_full/hardware/display/src/display_gralloc/'
                  if kind=='buffer' else str(work/'composer')+'/')+vdi[3:]+'.cpp'
        conf = (HERE/driver/'one.ninja.in').read_text().split('build ')[0]
        conf = conf.replace('@WORK@',str(work/driver)).replace('@ROOT@',str(work))
        conf = conf.replace('include_dirs = ', 'include_dirs = -I../../drivers/interface/display/buffer ')
        (wd/'one.ninja').write_text(conf+f'build {wd}/vdi.o: cxx {source}\n')
        rule = (HERE/driver/'trial.ninja.in').read_text().replace(lib,vdi)
        libs = [str(work/driver/(lib+'.z.so')), 'hiviewdfx/hilog/libhilog.so',
                'commonlibrary/c_utils/libutils.z.so','communication/ipc/libipc_single.z.so']
        rule = re.sub(r': solink .*', ': solink @WORK@/vdi.o '+' '.join(libs),rule)
        (wd/'all.ninja').write_text(rule.replace('@WORK@',str(wd)))
        return wd/(vdi+'.z.so')
    if group in ('allocator','composer'):
        for template, output in [('trial.ninja.in','all.ninja'),('one.ninja.in','one.ninja')]:
            (wd/output).write_text((HERE/group/template).read_text().replace('@WORK@',str(wd)).replace('@ROOT@',str(work)))
        lib = 'buffer' if group=='allocator' else 'composer'
        return wd/f'libdisplay_{lib}_vendor.z.so'
    rules = re.findall(r'^rule (?:cxx|cc|solink)\n(?:  .*\n)+',Path('toolchain.ninja').read_text(),re.M)
    if len(rules) != 3:
        raise ValueError('unexpected GN toolchain')
    main = f'pool build_toolchain_link_pool\n  depth = 1\nbuilddir = {wd}\n'+''.join(rules)
    ld = ninja(LINK[group])
    line = next(l for l in ld.splitlines() if ': solink ' in l)
    name = Path(line.split()[1]).name
    objects = line.split(': solink ')[1].split(' |')[0].split()
    if group == 'audio':
        # Rebuild every object including callers of RendererInServer against the same class layout.
        flags = ld.split('build ')[0].replace('include_dirs = ', f'include_dirs = -I{wd} ')
        for prev, source in re.findall(r'^build (\S+\.o): cxx (\S+)', ld, re.M):
            if prev not in objects:
                continue
            if Path(source).stem in ('renderer_in_server','audio_service'):
                source = str(wd/Path(source).name)
            obj = str(wd/Path(prev).name)
            flags += f'build {obj}: cxx {source}\n'
            objects[objects.index(prev)] = obj
        child = wd/'renderer_in_server.ninja'
        child.write_text(flags)
        main += f'subninja {child}\n'
        mapping = {}
    for key, (src, _, _) in mapping.items():
        if not key.startswith(group+'/') or not key.endswith('.cpp'):
            continue
        stem = Path(key).stem
        cc = ld
        if group == 'rs' and '/composer/' in src:
            cc = ninja(RS+'composer/librender_composer')
        if group == 'slider':
            cc = ninja(S)
        matches = re.findall(r'^build (\S+/'+stem+r'\.o): cxx (\S+)', cc, re.M)
        if len(matches)!=1 or matches[0][1]!='../../'+src or objects.count(matches[0][0])!=1:
            raise ValueError((key,matches,src))
        prev, orig = matches[0]
        obj = str(wd/(stem+'.o'))
        flags = cc.split('build ')[0]
        extra = f'-I{wd} -I{Path(orig).parent} '
        if stem == 'rs_uifirst_manager':
            extra += '-DPANTHER_RASTER '
        if group == 'fcodec':
            extra += '-DSA30_REPLAY -I../../foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include '
        flags = flags.replace('include_dirs = ', 'include_dirs = '+extra)
        child = wd/(stem+'.ninja')
        child.write_text(flags+f'build {obj}: cxx {work/key}\n')
        main += f'subninja {child}\n'
        objects[objects.index(prev)] = obj
    if group == 'fcodec':
        for lib in ['graphic/graphic_surface/libsync_fence.z.so', 'systemabilitymgr/samgr/libsamgr_proxy.z.so',
                    'communication/ipc/libipc_single.z.so']:
            if lib not in objects:
                objects.append(lib)
    args = ld.split(line,1)[1].split('\nbuild ')[0]
    args = re.sub(r'  output_dir = .*','  output_dir = '+str(wd),args)
    args = re.sub(r'cache-dir=\S+', 'cache-dir='+str(wd/'cache'),args)
    flags = ''.join(l+'\n' for l in ld.split(line,1)[0].splitlines()
                    if l.startswith(('target_output_name =','root_out_dir =','target_out_dir =','label_name =')))
    flags = re.sub(r'root_out_dir = .*','root_out_dir = '+str(wd),flags)
    target = wd/name
    main += flags+f'build {target} {wd}/lib.unstripped/{target}: solink '+' '.join(objects)+args+'\n'
    (wd/'all.ninja').write_text(main)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path,help='isolated out/panther')
    parser.add_argument('--work',default='p0-build')
    parser.add_argument('--prepare-only', action='store_true')
    groups = [*LINK, 'allocator', 'buffer_vdi', 'composer', 'composer_vdi']
    parser.add_argument('--groups', nargs='+',choices=groups,default=groups)
    args = parser.parse_args()
    if not re.fullmatch(r'p0-[A-Za-z0-9_-]+',args.work):
        parser.error('work must be a local directory name starting with p0-')
    os.chdir(args.out)
    tree = Path('../..')
    work = Path(args.work)
    work.mkdir()
    mapping = prepare(work, tree)
    os.environ['PATH'] = str((tree/'prebuilts/python/linux-x86/current/bin').resolve())+':'+os.environ['PATH']
    for group in args.groups:
        target = generate(work,mapping,group)
        if not args.prepare_only:
            subprocess.run([tree/'prebuilts/build-tools/linux-x86/bin/ninja','-j4','-f',
                            work/group/'all.ninja', target],check=True)
            print(target,hashlib.sha256(target.read_bytes()).hexdigest(),flush=True)


if __name__ == '__main__':
    main()
