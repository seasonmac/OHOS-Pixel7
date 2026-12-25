"""Exercise the production texture dispatch with fake SurfaceBuffer and Vulkan hooks."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class TextureDispatchTest(unittest.TestCase):
    def test_dispatch(self):
        header = Path(__file__).resolve().parents[1] / 'performance/panther/native-vk/rs/video.h'
        source = header.read_text()
        dispatch = source[source.index('bool PantherLinearSdr10'):source.index('bool DrawPantherVideo')]
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'dispatch'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Werror', '-x', 'c++', '-', '-o', binary],
                           input=STUBS + dispatch + CASES, text=True, check=True)
            for mode in ['legacy', 'current']:
                subprocess.run([binary, mode], check=True)


STUBS = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <vector>
enum { GRAPHIC_PIXEL_FMT_RGBA_1010102, GRAPHIC_PIXEL_FMT_RGBA_8888, GRAPHIC_PIXEL_FMT_RGBX_8888,
       GRAPHIC_PIXEL_FMT_BGRA_8888, GRAPHIC_PIXEL_FMT_BGRX_8888 };
enum { BUFFER_USAGE_PROTECTED=1, BUFFER_USAGE_HW_RENDER=2, GSERROR_OK=0 };
enum class GraphicColorGamut { GRAPHIC_COLOR_GAMUT_SRGB, OTHER };
namespace HDI::Display::Graphic::Common::V1_0 {
enum CM_ColorSpaceType { CM_COLORSPACE_NONE, CM_SRGB_FULL, PQ };
enum { ATTRKEY_HDR_METADATA_TYPE=3, ATTRKEY_HDR_PROCESSED=6 };
}
using namespace HDI::Display::Graphic::Common::V1_0;
struct Buffer {
    int fd=7, format=GRAPHIC_PIXEL_FMT_RGBA_1010102, usage=2, width=1080, height=2292;
    int stride=4352, size=4352*2292, reserveFds=1, reserveInts=1, reserve[2]={8,0x504d4401};
    int colorStatus=0, listStatus=0;
    CM_ColorSpaceType space=CM_SRGB_FULL;
    std::vector<uint32_t> keys{1};
    Buffer* GetBufferHandle(){return this;}
    int GetUsage(){return usage;}
    int GetFormat(){return format;}
    int ListMetadataKeys(std::vector<uint32_t>& out){out=keys; return listStatus;}
};
struct MetadataHelper {
    static int GetColorSpaceType(Buffer* b, CM_ColorSpaceType& s){s=b->space; return b->colorStatus;}
};
struct BufferDrawParam {
    Buffer* buffer;
    GraphicColorGamut targetColorGamut=GraphicColorGamut::GRAPHIC_COLOR_GAMUT_SRGB;
    bool ignoreAlpha=false;
    int srcRect=1,dstRect=2;
};
struct SkImage {} pixel;
template<class T> using sk_sp=T*;
namespace Drawing {
struct SkiaImage {void SetSkImage(SkImage* s){assert(s==&pixel);}};
struct Image {template<class T> T* GetImpl(){static T impl; return &impl;}};
struct SamplingOptions {};
enum class SrcRectConstraint { STRICT_SRC_RECT_CONSTRAINT };
}
struct RSPaintFilterCanvas {
    bool GetGPUContext(){return true;}
    int draws=0;
    template<class... T> void DrawImageRect(T...){++draws;}
};
bool nativeDrawing=true, legacy=false;
struct {int textures=0;} pantherMetrics;
int calls=0, result=0;
int sample10(int,unsigned,unsigned,unsigned,unsigned,bool opaque,SkImage** out){
    assert(!opaque); ++calls; *out=&pixel; return result;
}
int sample8(int,unsigned,unsigned,unsigned,unsigned,bool bgra,bool opaque,SkImage** out){
    assert(bgra && opaque); *out=&pixel; return 0;
}
#define RS_TRACE_NAME_FMT(...)
#define RTLD_NOW 1
#define RTLD_LOCAL 2
void* dlopen(const char*,int){return &pixel;}
void* dlsym(void*,const char* name){
    if(!strcmp(name,"pantherSample")) return reinterpret_cast<void*>(sample8);
    assert(!strcmp(name,"pantherSample1010102"));
    return legacy ? nullptr : reinterpret_cast<void*>(sample10);
}
"""

CASES = r"""
int main(int, char** argv){
    legacy=!strcmp(argv[1],"legacy");
    RSPaintFilterCanvas canvas;
    Buffer b;
    BufferDrawParam p{&b};
    auto reject=[&]{
        assert(!DrawPantherTexture(canvas,p));
        assert(!calls && !canvas.draws);
        b=Buffer{};
    };
    b.reserve[1]=0; reject();
    b.reserveFds=0; reject();
    b.usage=3; reject();
    b.usage=0; reject();
    b.stride=4320; reject();
    --b.size; reject();
    b.space=PQ; reject();
    b.space=CM_COLORSPACE_NONE; reject();
    b.colorStatus=-1; reject();
    b.listStatus=-1; reject();
    for(unsigned i=3;i<=6;++i){b.keys.push_back(i); reject();}
    p.targetColorGamut=GraphicColorGamut::OTHER; reject();
    p.targetColorGamut=GraphicColorGamut::GRAPHIC_COLOR_GAMUT_SRGB;
    if(legacy) reject();
    else {
        result=-1;
        assert(!DrawPantherTexture(canvas,p) && calls==1 && !canvas.draws);
        result=0;
        assert(DrawPantherTexture(canvas,p) && calls==2 && canvas.draws==1);
    }
    b.format=GRAPHIC_PIXEL_FMT_BGRX_8888;
    assert(DrawPantherTexture(canvas,p));
    assert(canvas.draws==(legacy?1:2) && pantherMetrics.textures==canvas.draws);
}
"""
