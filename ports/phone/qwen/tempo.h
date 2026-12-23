#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace sa30 {
// WSOLA, mono 24 kHz. Copy real waveform periods; no change of sample rate.
// Each 10 ms synthesis hop blends with the best matching nearby input window.
inline std::vector<short> stretch(const std::vector<short>& x, int length) {
    int size=int(x.size());
    if(size==length || size<480 || length<480) return x;
    constexpr int hop=240;
    std::vector<short> y(length);
    std::copy_n(x.begin(),2*hop,y.begin());
    for(int at=hop;at+hop<length;at+=hop) {
        const int count=std::min(2*hop,length-at);
        int expected=int(int64_t(at)*size/length);
        expected=std::min(expected,size-count);
        int best=expected;
        double score=-2;
        double energy=1;
        for(int j=0;j<hop;j+=3) energy+=double(y[at+j])*y[at+j];
        for(int pos=std::max(0,expected-156);pos<=std::min(size-count,expected+156);++pos) {
            double xx=1,xy=0;
            for(int j=0;j<hop;j+=3) {
                xx+=double(x[pos+j])*x[pos+j];
                xy+=double(x[pos+j])*y[at+j];
            }
            const double match=xy/std::sqrt(energy*xx)-0.00002*std::abs(pos-expected);
            if(match>score) {score=match; best=pos;}
        }
        for(int j=0;j<hop;++j)
            y[at+j]=short(((hop-j)*y[at+j]+j*x[best+j])/hop);
        std::copy_n(x.begin()+best+hop,count-hop,y.begin()+at+hop);
    }
    return y;
}
}
