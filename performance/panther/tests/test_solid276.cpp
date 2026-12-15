#include "solid276.h"
#include <cassert>
#include <cstdio>
int main(){
    for(auto w:{1080u,2400u,4096u}){
        unsigned h=w==4096?2048:2400;
        size_t n=size_t(w)*h*4;
        std::vector<uint8_t> image(n),encoded,out(n);
        for(size_t i=0;i<n;i+=4)image[i]=255;
        for(size_t i=10000;i<90000;++i)image[i]=i;
        assert(solid276::encode(image.data(),n,w,h,32,encoded));
        assert(solid276::decode(encoded.data(),encoded.size(),out.data(),n));
        assert(out==image);
        printf("%u %u %zu %zu\n",w,h,n,encoded.size());
        encoded[12]=33;
        assert(!solid276::decode(encoded.data(),encoded.size(),out.data(),n));
        encoded[12]=31;
        if(n>16777216)assert(!solid276::decode(encoded.data(),encoded.size(),out.data(),n));
    }
    assert(!solid276::bytes(4096,2049,32));
    assert(!solid276::bytes(2400,2400,31));
    assert(!solid276::bytes(0,4000,32));
}
