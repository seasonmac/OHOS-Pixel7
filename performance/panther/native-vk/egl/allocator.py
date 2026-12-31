from pathlib import Path as P
import hashlib,subprocess,os,re
base=P('codex-b125')
w=P(__file__).resolve().parent.name
assert re.fullmatch(r'diag162\.[a-zA-Z0-9]{8}',w)
assert hashlib.sha256((base/'libdisplay_buffer_vendor.z.so').read_bytes()).hexdigest()=='4ba2ad49dc3121c5eb09e21a4db7b438f82a2b5008a172634de545df84a1bf7d'
for name in ['trial.ninja','one.ninja','display_gralloc_gbm.cpp']:
 s=(base/name).read_text().replace(base.name,w)
 if name.endswith('cpp'):
  assert hashlib.sha256(s.encode()).hexdigest()=='ff43ffac47751dccb9ffec55b0acd5240196c39e2b1e8f7dc86916cbc944a870'
  s=s.replace('bufferHandle->width = hdi_gbm_bo_get_width(bo);','bufferHandle->width = info->width;')
  s=s.replace('    struct gbm_bo *bo =\n        hdi_gbm_bo_create(grallocManager->gbmDevice, info->width,','''    // Mali linear RGBA imports require a 64-byte row pitch. The visible
    // width stays unchanged, including for a 1080-pixel producer.
    uint32_t storageWidth = info->width;
    constexpr uint64_t gpuUsage = (1ULL << 8) | (1ULL << 9) | (1ULL << 10);
    const bool rgba = info->format == PIXEL_FMT_RGBA_8888 || info->format == PIXEL_FMT_BGRA_8888 ||
        info->format == PIXEL_FMT_RGBX_8888 || info->format == PIXEL_FMT_BGRX_8888;
    if (rgba && !(info->usage & (1ULL << 11)) && (info->usage & gpuUsage) && storageWidth <= UINT32_MAX - 15U) {
        storageWidth = (storageWidth + 15U) & ~15U;
    }
    // Both linear 4:2:0 planes share the byte pitch. Keep the logical
    // dimensions for the decoder and place UV at pitch * visible height.
    const bool yuv = info->format == PIXEL_FMT_YCBCR_420_SP || info->format == PIXEL_FMT_YCRCB_420_SP;
    if (yuv && !(info->usage & (1ULL << 11)) && !((info->width | info->height) & 1U) &&
        storageWidth <= UINT32_MAX - 63U) {
        storageWidth = (storageWidth + 63U) & ~63U;
    }
    struct gbm_bo *bo =
        hdi_gbm_bo_create(grallocManager->gbmDevice, storageWidth,''')
  assert 'gbmDevice, storageWidth' in s
 (P(w)/name).write_text(s)
env=dict(os.environ)
env['PATH']=str(P('../../prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
subprocess.run(['../../prebuilts/build-tools/linux-x86/bin/ninja','-f',w+'/trial.ninja'],env=env,check=True)
