#pragma once
#include "timeline.h"
#include <cstring>

namespace sa30 {
inline int deliverAudio(Pipe& pipe, const unsigned char* data, int bytes, uint64_t& skipped) {
    if(!pipe.live || !data || bytes<=0 || bytes%2) return -1;
    // There is a single writer, so the consumer can only increase free space.
    // Drop a complete delta on overload, never a partial delta or the session.
    const auto samples=uint64_t(bytes/2);
    const auto used=pipe.output.write.load()-pipe.output.read.load();
    constexpr auto capacity=sizeof(pipe.output.samples)/sizeof(short);
    if(used>capacity) return -1;
    if(samples>capacity-used) {
        skipped+=samples;
        return 0;
    }
    short tmp[1600];
    while(bytes>0) {
        int n=std::min(bytes,3200);
        std::memcpy(tmp,data,n);
        if(!pipe.output.send(tmp,n/2)) return -1;
        data+=n; bytes-=n;
    }
    return 0;
}
}
