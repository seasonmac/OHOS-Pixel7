#pragma once
#include "sparse119.h"
// Self-contained RGBA blocks. No temporal dependency. 0 = zero, 1 = solid, 2 = literal.
namespace solid276 {
constexpr uint32_t magic=0x36373253u;
constexpr size_t block=256;
// Slot 32 transmits an image without populating the temporal cache.
inline size_t bytes(uint32_t w,uint32_t h,uint32_t slot){
    if(slot<32)return sparse119::bytes(w,h);
    if(slot!=32 || !w || !h || w>4096 || h>4096)return 0;
    const size_t n=size_t(w)*h*4;
    return n>=4194304 && n<=32*1024*1024?n:0;
}
inline bool encode(const uint8_t* px,size_t n,uint32_t w,uint32_t h,uint32_t slot,std::vector<uint8_t>& out){
    out.clear();
    if(!px||n<4194304||n!=bytes(w,h,slot))return false;
    const size_t count=(n+block-1)/block;
    const uint32_t header[4]={magic,w,h,slot};
    out.resize(16+(count+3)/4,0);
    memcpy(out.data(),header,16);
    for(size_t i=0;i<count;++i){
        const size_t off=i*block,len=n-off<block?n-off:block;
        const auto* p=px+off;
        uint32_t color;
        memcpy(&color,p,4);
        const unsigned type=memcmp(p,p+4,len-4)?2u:(color?1u:0u);
        const size_t take=type==2?len:type*4;
        if(out.size()+take>n/2){out.clear();return false;}
        out[16+i/4]|=uint8_t(type<<(2*(i%4)));
        if(take)out.insert(out.end(),p,p+take);
    }
    return true;
}
inline bool decode(const uint8_t* src,size_t len,uint8_t* dst,size_t n){
    if(!src||!dst||len<16||n<4194304||len>n/2)return false;
    uint32_t h[4];memcpy(h,src,16);
    if(h[0]!=magic||n!=bytes(h[1],h[2],h[3]))return false;
    const size_t count=(n+block-1)/block;
    size_t pos=16+(count+3)/4;
    if(pos>len||(count%4 && src[pos-1]>>(2*(count%4))))return false;
    for(size_t i=0;i<count;++i){
        const size_t off=i*block,part=n-off<block?n-off:block;
        const unsigned type=(src[16+i/4]>>(2*(i%4)))&3u;
        const size_t take=type==2?part:type*4;
        if(type==3||take>len-pos)return false;
        if(type==2)memcpy(dst+off,src+pos,part);
        else if(type==0)memset(dst+off,0,part);
        else {
            uint32_t color;memcpy(&color,src+pos,4);
            for(size_t j=0;j<part;j+=4)memcpy(dst+off+j,&color,4);
        }
        pos+=take;
    }
    return pos==len;
}
}
