#define TEST_PLAN
#include "confirm.c"
#include <assert.h>

int main(void)
{
    unsigned char data[SIZE] = {'D','E','V','I',3,0,15,0,
                                [48]=2,4,0,0,2,3,0,0};
    unsigned char test[SIZE];
    for (int i = 0; i < SIZE; ++i) {
        for (int bit = 1; bit <= 128; bit <<= 1) {
            memcpy(test, data, SIZE);
            test[i] ^= bit;
            unsigned char original[SIZE];
            memcpy(original, test, SIZE);
            int result = plan(test);
            if (i == 49 && bit == SUCCESS)
                assert(result == 0);
            else if (i < 8 || (i >= 48 && i < 56))
                assert(result == -1);
            else {
                assert(result == 1);
                original[49] |= SUCCESS;
            }
            assert(!memcmp(test, original, SIZE));
        }
    }
    assert(plan(data) == 1 && data[49] == 6 && plan(data) == 0);
    data[49] |= FASTBOOT_OK;
    assert(plan(data) == 0 && data[49] == 14);
}
