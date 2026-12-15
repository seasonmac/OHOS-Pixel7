#pragma once
#include <cstdint>
#include <cstring>
#include <vector>
// A self-contained little-endian RGBA image. Never reference mutable previous pixels.
namespace sparse119 {
constexpr uint32_t magic=0x39315350;
constexpr size_t block=512;
inline size_t bytes(uint32_t w,uint32_t h) {
    if(!w || !h || w>4096 || h>4096)return 0;
    size_t n=size_t(w)*h*4;
    return n>=262144 && n<=16*1024*1024?n:0;
}
inline bool encode(const uint8_t* pixels,size_t n,uint32_t w,uint32_t h,uint32_t slot,std::vector<uint8_t>& out){
    out.clear();
    if(!pixels || !n || n!=bytes(w,h) || slot>=32)return false;
    const uint32_t header[4]={magic,w,h,slot};
    const size_t count=(n+block-1)/block;
    const size_t start=16+(count+7)/8;
    out.resize(start,0);
    memcpy(out.data(),header,16);
    static const uint8_t zero[block]={};
    for(size_t i=0;i<count;++i){
        size_t off=i*block,len=n-off<block?n-off:block;
        if(!memcmp(pixels+off,zero,len))continue;
        if(out.size()+len>n/2){out.clear();return false;}
        out[16+i/8]|=uint8_t(1u<<(i%8));
        out.insert(out.end(),pixels+off,pixels+off+len);
    }
    return true;
}
inline bool decode(const uint8_t* src,size_t len,uint8_t* dst,size_t n) {
    if(!src || !dst || len<16 || !n)return false;
    uint32_t h[4];memcpy(h,src,16);
    if(h[0]!=magic || h[3]>=32 || bytes(h[1],h[2])!=n || len>n/2)return false;
    const size_t count=(n+block-1)/block;
    size_t pos=16+(count+7)/8;
    if(len<pos || (count%8 && (src[pos-1]>>(count%8))))return false;
    for(size_t i=0;i<count;++i){
        size_t off=i*block,take=n-off<block?n-off:block;
        if(src[16+i/8]&(1u<<(i%8))){
            if(take>len-pos)return false;
            memcpy(dst+off,src+pos,take);
            pos+=take;
        }else memset(dst+off,0,take);
    }
    return pos==len;
}
}
