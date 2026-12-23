#pragma once
#include "timeline.h"
namespace sa30 {
// Only the selected stereo S16 stream may enter. All storage is allocated before playback.
struct Stream {
    short original[48000*3][2]{};
    unsigned capture=0, play=0, pos=0;
    int sum=0, count=0;
    bool voice=false;
    short sample=0;
    void process(Pipe& pipe, unsigned rate, short* pcm, unsigned frames, bool tail=false) {
        if (rate!=44100 && rate!=48000) return;
        uint64_t base=pipe.frames.load();
        if(tail) {
            if(!pipe.tailStart) pipe.tailStart=base;
            std::fill_n(pcm,2ULL*frames,short(0));
        }
        for(unsigned i=0;i<frames;++i,pcm+=2) {
            if(!tail) {
                sum+=(int(pcm[0])+pcm[1])/2;
                count++;
                capture+=16000;
                if(capture>=rate) {
                    short mono=sum/count;
                    if(!pipe.input.send(&mono,1)) pipe.overflow++;
                    sum=count=0;
                    capture-=rate;
                }
            }
            auto& slot=original[pos];
            std::swap(pcm[0],slot[0]);
            std::swap(pcm[1],slot[1]);
            if(++pos==rate*3) pos=0;
            if(base+i<rate*3) continue;
            if(!play || play>=rate) {
                if(play>=rate) play-=rate;
                voice=pipe.output.take(&sample,1)==1;
                if(voice) pipe.consumed++;
            }
            if(voice) pcm[0]=pcm[1]=sample;
            play+=24000;
        }
        pipe.frames+=frames;
    }
};
}
