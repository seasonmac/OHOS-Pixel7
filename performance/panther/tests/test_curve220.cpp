// Host harness wraps the exact GetAnimationValue method extracted from the production header.
#include <cassert>
#include <cmath>
#include <cstdio>
#include <type_traits>
#include <array>
enum class RSPropertyUnit { ANGLE_ROTATION, OTHER };
template<class T> struct Property {
    T current;
    RSPropertyUnit unit;
    T Get() const { return current; }
    RSPropertyUnit GetPropertyUnit() const { return unit; }
};
struct RSValueEstimator {
    static bool IsRotationAngle(const Property<float>& p) { return p.GetPropertyUnit()==RSPropertyUnit::ANGLE_ROTATION; }
    template<class T> T Estimate(float f, T a, T b) { return a*(1.0f-f)+b*f; }
};
template<class T> struct Estimator: RSValueEstimator {
    T startValue_,endValue_,lastValue_;
    Property<T>* property_;
    #include "method220.inc"
};
int main(int argc,char**) {
    const bool patched=argc>1;
    int failures=0, mismatches=0, controls=0;
    for(float start: {-270.f,-180.f,-90.f,90.f,180.f,270.f}) {
        for(int i=1;i<10000;i++) {
            float f=i/10000.f;
            Property<float> p{start,RSPropertyUnit::ANGLE_ROTATION};
            Estimator<float> e{{},start,0,start,&p};
            p.current=e.GetAnimationValue(f,true);
            float y=e.GetAnimationValue(1,true);
            failures+=std::abs(y)>1e-6f;
            mismatches+=y!=0;
            for(float delta: {0.f,0.0000152587890625f,-3.5f,7.25f}) {
                for(auto unit: {RSPropertyUnit::OTHER,RSPropertyUnit::ANGLE_ROTATION}) {
                    p={start+delta,unit};
                    e.lastValue_=start;
                    float expected=p.current+(e.Estimate(f,start,0.f)-start);
                    float actual=e.GetAnimationValue(f,true);
                    if(unit==RSPropertyUnit::OTHER || p.current!=start) {
                        assert(actual==expected);
                        ++controls;
                    } else if(patched)assert(actual==e.lastValue_);
                }
            }
            p={0,RSPropertyUnit::ANGLE_ROTATION};
            assert(e.GetAnimationValue(f,false)==e.Estimate(f,start,0.f));
            e.property_=nullptr;
            assert(e.GetAnimationValue(f,true)==e.Estimate(f,start,0.f));
        }
    }
    Property<double> d{2.,RSPropertyUnit::ANGLE_ROTATION};
    Estimator<double> de{{},0.,1.,1.,&d};
    assert(de.GetAnimationValue(0.5f,true)==1.5);
    std::printf("two_step=59994 residual_gt_1e-6=%d nonzero=%d controls=%d\n",failures,mismatches,controls);
    return mismatches!=0;
}
