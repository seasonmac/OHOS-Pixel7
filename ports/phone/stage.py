"""Stage the server products. Never search arbitrary prior build directories."""
import argparse
from pathlib import Path
import re
import shutil

TARGETS = {
    'audio/libaudio_process_service.z.so':'system/lib64',
    'rs/librender_service.z.so':'system/lib64',
    'slider/libarkui_slider.z.so':'system/lib64',
    'fcodec/libfcodec.z.so':'system/lib64',
    'allocator/libdisplay_buffer_vendor.z.so':'vendor/lib64/passthrough',
    'buffer_vdi/libdisplay_buffer_vdi_impl.z.so':'vendor/lib64/passthrough',
    'composer/libdisplay_composer_vendor.z.so':'vendor/lib64',
    'composer_vdi/libdisplay_composer_vdi_impl.z.so':'vendor/lib64',
}


def put(src, folder):
    if not src.is_file() or src.is_symlink():
        raise ValueError(src)
    folder.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,folder/src.name)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','core','service','policy','graphics','dest'):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    args.dest.mkdir(parents=True,exist_ok=False)
    overlay=args.dest/'components'
    for path,directory in TARGETS.items():
        put(args.core/path,overlay/directory)
    for name in ['sa30d','libsa30_audio.z.so','libsa30_qwen.so']:
        put(args.service/name,overlay/('system/bin' if name=='sa30d' else 'system/lib64'))
    for name in ['policy.31','file_contexts','service_contexts']:
        put(args.policy/name,overlay/'system/etc/selinux/targeted'/('policy' if name=='policy.31' else 'contexts'))
    stages=dict(re.findall(r'^(skia|gan|loader) (diag162\.[a-zA-Z0-9]+)$',args.graphics.read_text(),re.M))
    for kind,name in [('skia','libskia_canvaskit.z.so'),('gan','native.o'),('loader','libEGL.so')]:
        put(args.out/stages[kind]/name,args.dest/'objects')
    for name in ['rs/librender_service.z.so','allocator/libdisplay_buffer_vendor.z.so']:
        put(args.core/name,args.dest/'objects')


if __name__=='__main__':
    main()
