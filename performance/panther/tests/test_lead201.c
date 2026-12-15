#include <assert.h>
#include <math.h>
#include "lead201.h"
int main(void) {
    assert(lead201(1,1,1,1,1./30)==.050);
    assert(lead201(1,1,1,0,1./30)==.050);
    assert(!lead201(0,1,1,1,1./30));
    assert(!lead201(1,0,1,1,1./30));
    assert(!lead201(1,1,0,1,1./30));
    assert(!lead201(1,1,1,2,1./30));
    assert(!lead201(1,1,1,1,1./25));
    assert(!lead201(1,1,1,1,NAN));
}
