// Portrait panther calibration. Only use with the measured 1080 x 2292
// DevProbe viewport and OHOS R,G,B,X byte layout.
#pragma once
#include <stdint.h>
#include "calibration.h"

static double channel(const double *ramp, unsigned v)
{
    unsigned i = v / 64;
    return ramp[i] + (ramp[i+1]-ramp[i]) * (v%64) / (i == 3 ? 63 : 64);
}

static double color(const double *lut, uint32_t p)
{
    return channel(lut+1, p&255) + channel(lut+6, (p>>8)&255) + channel(lut+11, (p>>16)&255);
}

// Integrate each calibrated cell using a fixed grid. Also return a uniform
// area-weighted baseline for the same frame, without retaining any pixels.
static double leakage(const uint32_t *content, unsigned stride, const double *lut, double *mean)
{
    double weighted = 0, area = 0;
    for (int j=1; j<10; ++j) {
        for (int i=1; i<10; ++i) {
            double dx = X[i]-X[i-1], dy = Y[j]-Y[j-1];
            double sum = 0;
            for (int y=0; y<8; ++y) {
                unsigned row = (unsigned)((Y[j-1]+dy*(y+0.5)/8)*22.92);
                for (int x=0; x<8; ++x) {
                    unsigned col = (unsigned)((X[i-1]+dx*(x+0.5)/8)*10.8);
                    sum += color(lut,content[row*stride+col]);
                }
            }
            area += dx*dy*sum/640000;
            weighted += (X_LUX[i]-X_LUX[i-1])*(Y_LUX[j]-Y_LUX[j-1])*sum/(64*96*96);
        }
    }
    double scale = lut[0]/(lut[5]+lut[10]+lut[15]);
    *mean = area*scale;
    return weighted*scale;
}
