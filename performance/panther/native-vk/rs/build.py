from pathlib import Path as P
import sys
import subprocess as sp, os, re, hashlib, shutil
work=P(__file__).resolve().parent
w=work.name
assert work.parent==P.cwd() and re.fullmatch(r'diag162\.[a-zA-Z0-9]+',w)
root=P('../..')
env=dict(os.environ)
env['PATH']=str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def verify(p,digest):
 assert hashlib.sha256(P(p).read_bytes()).hexdigest()==digest,p
header=P('draw/surface.h')
src=root/'foundation/graphic/graphic_2d/rosen/modules/2d_graphics/include'/header
(work/header).parent.mkdir(exist_ok=True)
(work/header).write_text(src.read_text().replace('friend class SkiaSurface;', 'friend class SkiaSurface;\n    friend struct PantherSurface;'))
raster=P("platform/ohos/backend/rs_surface_frame_ohos_raster.h")
frame=(root/"foundation/graphic/graphic_2d/rosen/modules/render_service_base/src"/raster).read_text()
marker="    friend class RSSurfaceOhosRaster;"
assert frame.count(marker)==1
(work/raster).parent.mkdir(parents=True,exist_ok=True)
(work/raster).write_text(frame.replace(marker,marker+"\n    friend struct NativeFrame;"))
files={}
for stem in ['rs_screen_render_node_drawable','rs_surface_render_node_drawable','rs_base_render_engine']:
 src=next(P('diag162.uStQBC69/src' if stem=='rs_base_render_engine' else 'diag162.nwMJnjUR/src').rglob(stem+'.cpp'))
 s=src.read_text()
 if stem.startswith('rs_screen'):
  marker="    if (isRenderSkipIfScreenOff_ && !params->IsActiveRectChanged()) {"
  assert s.count(marker)==1
  s='#include "metrics.h"\n'+s.replace(marker,"""    // The connector shutdown can block the composer for several vsyncs.
    // Only defer main-panel work during the synchronous HDI power-off call.
    if (params->GetScreenId() == 0 && pantherPanelPowerOff.load() != 0 &&
        !params->HasMirrorScreen() && !params->IsMirrorScreen() && !params->IsActiveRectChanged() &&
        !screenProperty.GetDisablePowerOffRenderControl() && RSSystemProperties::GetSkipDisplayIfScreenOffEnabled()) {
        RS_TRACE_NAME("PantherVK panel powering off");
        isRenderSkipIfScreenOff_ = true;
    }
"""+marker)
  wait="    RSUniRenderThread::Instance().WaitUntilScreenNodeBufferReleased(*this);"
  assert s.count(wait)==1
  s=s.replace(wait, """    {
        RS_TRACE_NAME("PantherVK screen buffer release wait");
        if (!RSUniRenderThread::Instance().WaitUntilScreenNodeBufferReleased(*this)) {
            RS_TRACE_NAME("PantherVK screen release unavailable");
        }
    }""")
  s=s.replace('#include "panther_ui.h"\n#include "panther_client.h"','#include "native.h"')
  s=s[:s.index('            // A partial, mirrored')]+s[s.index('            if (LIKELY(uniParam->NeedClipForPartialRender()',s.index('            // A partial, mirrored')):]
  s=s.replace('            }\n            }\n#ifdef USE_PRIMITIVE\n            bool isRegionClipped','            }\n#ifdef USE_PRIMITIVE\n            bool isRegionClipped')
  s=s[:s.index('            pantherScreen=')]+ '            RSRenderNodeDrawable::OnDraw(*curCanvas_);\n'+s[s.index('            pantherScreen=nullptr;')+len('            pantherScreen=nullptr;\n'):]
  s=s.replace('    curCanvas_ = std::make_shared<RSPaintFilterCanvas>(drSurface.get());','    NativeFrame nativeFrame;\n    ++pantherMetrics.frames;\n    if (!isHdrOn) {\n        ComposerScreenInfo targetInfo;\n        RSComposerClient::ConvertScreenInfo(screenInfo, targetInfo);\n        auto targetConfig = RSBaseRenderUtil::GetFrameBufferRequestConfig(\n            targetInfo, false, params->GetNewColorSpace(), params->GetNewPixelFormat());\n        nativeFrame.Bind(renderFrame->GetFrame().get(),drSurface,targetConfig.width,targetConfig.height);\n    }\n    if (!nativeFrame.finish) ++pantherMetrics.fallback;\n    curCanvas_ = std::make_shared<RSPaintFilterCanvas>(drSurface.get());')
  flush='    renderFrame->Flush();\n    bufferGuard.SetAcquireFence(renderFrame->GetAcquireFence());'
  assert s.count(flush)==1
  s=s.replace(flush,'    bufferGuard.SetAcquireFence(nativeFrame.Present(*renderFrame));')
 elif stem.startswith('rs_surface'):
  s=s.replace('#include "panther_ui.h"','')
  s=s[:s.index('    if (!pantherScreen')]+s[s.index('    bool isRebuildingState',s.index('    if (!pantherScreen')):]
 else:
  s=s[:s.index('#include "video118.h"')]+'#include "video.h"\nnamespace OHOS { namespace Rosen {\n'+s[s.index("constexpr float DEFAULT_DISPLAY_NIT"):]
  a=s.index('    // Panther records SKPs')
  s=s[:a]+s[s.index('#ifdef RS_ENABLE_GL',a):]
  s=s.replace('!canvas.GetGPUContext() || linearVideo','nativeDrawing || !canvas.GetGPUContext() || linearVideo')
  a=s.index('        DrawBuffer(canvas, params);',s.index('const bool linearVideo'))
  s=s[:a]+'        if (linearVideo && DrawPantherVideo(canvas,params)) return;\n        if (!linearVideo && DrawPantherTexture(canvas,params)) return;\n        if (nativeDrawing) ++pantherMetrics.bitmap;\n'+s[a:]
 files[stem]=P(w)/src.name
 files[stem].write_text(s)
rules=re.findall(r'^rule (?:cxx|cc|solink)\n(?:  .*\n)+',P('toolchain.ninja').read_text(),re.M)
assert len(rules)==3
main='pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'\n'+''.join(rules)
def add(name,s):
 global main
 path=P(w)/(name+'.ninja')
 path.write_text(s)
 main+='subninja '+str(path)+'\n'
def unit(cc,stem):
 obj,rule,src=re.search(r'^build (\S+/'+stem+r'\.o): (cxx|cc) (\S+)',cc,re.M).groups()
 if stem not in files or files[stem].suffix=='.h':
  files[stem]=src
 dst=w+'/'+stem+'.o'
 flags=cc.split('build ')[0].replace('include_dirs = ',f'include_dirs = -I{w} -Icodex-r143 -I{P(src).parent} ')
 add(stem,flags+f'build {dst}: {rule} {files[stem]}\n')
 return ('diag162.uStQBC69/' if stem.startswith('rs_base') else 'diag162.nwMJnjUR/')+stem+'.o',dst
def screen():
 stem='rs_screen'
 cc=read('obj/foundation/graphic/graphic_2d/rosen/modules/render_service/librender_service')
 obj,src=re.search(r'^build (\S+/rs_screen\.o): cxx (\S+)',cc,re.M).groups()
 body=P(src).read_text()
 marker='    if (hdiScreen_->SetScreenPowerStatus(static_cast<GraphicDispPowerStatus>(powerStatus)) < 0) {'
 assert body.count(marker)==1
 files[stem]=work/'rs_screen.cpp'
 files[stem].write_text('#include "metrics.h"\n'+body.replace(marker,"""    const bool panelOff = id == 0 &&
        static_cast<GraphicDispPowerStatus>(powerStatus) == GraphicDispPowerStatus::GRAPHIC_POWER_STATUS_OFF;
    if (panelOff) {
        ++pantherPanelPowerOff;
    }
    const auto result = hdiScreen_->SetScreenPowerStatus(static_cast<GraphicDispPowerStatus>(powerStatus));
    if (panelOff) {
        --pantherPanelPowerOff;
    }
    if (result < 0) {"""))
 return obj,unit(cc,stem)[1]
def dumper():
 cc=read('obj/foundation/graphic/graphic_2d/rosen/modules/render_service/librender_service')
 obj,src=re.search(r'^build (\S+/rs_service_dumper\.o): cxx (\S+)',cc,re.M).groups()
 body=P(src).read_text()
 pos=body.index('    auto glVendor',body.index('-- DumpGpuInfo:'))
 files['rs_service_dumper']=P(w)/'rs_service_dumper.cpp'
 files['rs_service_dumper'].write_text('#include "metrics.h"\n'+body[:pos]+'    dumpString.append(OHOS::Rosen::pantherMetrics.Dump());\n'+body[pos:])
 return obj,unit(cc,'rs_service_dumper')[1]
def capture():
 stem='rs_surface_capture_task_parallel'
 cc=read('diag162.b59qfQQo/'+stem)
 src=next(P('diag162.b59qfQQo/src').rglob(stem+'.cpp'))
 verify(src,'60366f0ad6537b6b9f4a86155f51d12095a82f56f6ae52e03211bb4c79fd30fd')
 s=src.read_text()
 pos=s.index('namespace OHOS')
 s=s[:pos]+'#include "capture.h"\n'+s[pos:]
 start=s.index('bool RSSurfaceCaptureTaskParallel::Run(')
 a=s.index('    RSPaintFilterCanvas canvas(surface.get());',start)
 s=s[:a]+"""    PantherCapture capture;
    if (!captureConfig_.isHdrCapture && !captureParam.isFreeze) capture.Prepare(surface,
        !captureConfig_.windowSync && !captureConfig_.useDma);
"""+s[a:]
 a=s.index('    RSUniRenderThread::ResetCaptureParam();',start)
 a=s.index('\n',a)
 s=s[:a]+"""
    if (capture.buffer) {
        // Keep Ganesh operations on RSUniRenderThread. Only the synchronization
        // file, plain buffer, CPU pixel map and callback cross the thread boundary.
        int fd=-1;
        {
            RS_TRACE_NAME("PantherVK capture submit");
            if (capture.submit(&fd)!=0) {
                ++pantherMetrics.captureFailed;
                return false;
            }
        }
        sptr<SyncFence> fence=fd>=0?sptr<SyncFence>(new SyncFence(fd)):SyncFence::InvalidFence();
        bufferGuard.SetAcquireFence(fence);
        std::shared_ptr<Media::PixelMap> map(std::move(pixelMap_));
        RSBackgroundThread::Instance().PostTask([map, output=capture.buffer, fence, callback, id=nodeId_,
            config=captureConfig_, angle=finalRotationAngle_, error=errorCode_]() mutable {
            RS_TRACE_NAME("PantherVK capture completion");
            if (!PantherCapture::Read(output,fence,*map)) {
                ++pantherMetrics.captureFailed;
                RS_LOGE("PantherVK async capture failed");
                callback->OnSurfaceCapture(id,config,nullptr,error);
                return;
            }
            if (angle) map->rotate(angle);
            RSBaseRenderUtil::WritePixelMapToPng(*map);
            ++pantherMetrics.asyncCaptures;
            ++pantherMetrics.captures;
            callback->OnSurfaceCapture(id,config,map.get(),error);
        });
        return true;
    }
    if (!capture.Copy(*pixelMap_)) {
        RS_LOGE("PantherVK capture readback failed");
        return false;
    }
"""+s[a:]
 files[stem]=P(w)/src.name
 files[stem].write_text(s)
 return 'diag162.b59qfQQo/'+stem+'.o',unit(cc,stem)[1]
def link(ld,units):
 line=next(l for l in ld.splitlines() if ': solink ' in l)
 name=P(line.split()[1]).name
 inputs=line.split(': solink ')[1].split(' |')[0]
 for old,new in units:
  assert old in inputs.split(),old
  inputs=inputs.replace(old,new)
 args=ld.split(line,1)[1].split('\nbuild ')[0]
 args=re.sub(r'  output_dir = .*','  output_dir = '+w,args)
 args=re.sub(r'cache-dir=[^ ]+','cache-dir='+w+'/cache',args)
 dest=w+'/'+name
 flags=''.join(l+'\n' for l in ld.split(line,1)[0].splitlines() if l.startswith(('target_output_name =','root_out_dir =','target_out_dir =','label_name =')))
 flags=re.sub(r'root_out_dir = .*','root_out_dir = '+w,flags)
 add(name,flags+'build '+dest+' '+w+'/lib.unstripped/'+dest+': solink '+inputs+args+'\n')
def read(s):return P(s+'.ninja').read_text()



base=P('diag162.b59qfQQo')
verify(base/'librender_service.z.so','fda3948d154d7f573a652af1c2e31e7c8d4c399bed1d5ab3a73a08e25659a197')
link((base/'librender_service.z.so.ninja').read_text(),[screen(),dumper(),capture()]+[unit(read('codex-r143/one'),k) for k in ['rs_screen_render_node_drawable','rs_surface_render_node_drawable']]+[unit(read('codex-r143/engine'),'rs_base_render_engine')])
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j12','-k0','-f',work/'all.ninja'],env=env,check=True)
