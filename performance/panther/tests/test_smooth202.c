#include <stdlib.h>
#include <assert.h>
#include <math.h>
#include "smooth202.h"
int main(void) {
    double frame=1./30, delay;
    assert(!smooth202(0.,0.,frame,&delay));
    assert(!smooth202(.05,NAN,frame,&delay));
    assert(!smooth202(.05,.121,frame,&delay));
    assert(!smooth202(.05,-.121,frame,&delay));
    assert(!smooth202(.05,.03,.04,&delay));
    for(int i=-119;i<=119;i++){
        double e=i*.001;
        assert(smooth202(.05,e,frame,&delay));
        assert(fabs(delay-frame)<.0040001);
        assert((delay-frame)*e>=0);
        if(abs(i)<=8)assert(delay==frame);
    }
    for(int direction=-1;direction<=1;direction+=2){
        double e=.09*direction;
        for(int i=0;i<60;i++){
            assert(smooth202(.05,e,frame,&delay));
            e-=delay-frame;
        }
        assert(fabs(e)<.0081);
    }
}
