// Observe the two library-owned sentinel addresses without dereferencing them.
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv)
{
    if (argc != 3) return 1;
    const char *key = "_ZN4OHOS9SyncFence13INVALID_FENCEE";
    void *a = dlopen(argv[1], RTLD_NOW | RTLD_NOLOAD);
    void *b = dlopen(argv[2], RTLD_NOW | RTLD_NOLOAD);
    if (!a || !b) {
        printf("load error %s\n", dlerror());
        return 1;
    }
    void *x = dlsym(a, key);
    void *y = dlsym(b, key);
    if (!x || !y) return 2;
    // Both addresses refer to an OHOS sptr. Copy only its first pointer-sized field.
    void *p = nullptr;
    void *q = nullptr;
    memcpy(&p, x, sizeof(p));
    memcpy(&q, y, sizeof(q));
    Dl_info first = {}, second = {};
    if (!dladdr(x, &first) || !dladdr(y, &second)) return 3;
    printf("first=%s second=%s separate=%d initialized=%d/%d distinct=%d\n",
        first.dli_fname, second.dli_fname, x != y, p != nullptr, q != nullptr, p != q);
    fflush(stdout);
    return x && y && x != y && p && q && p != q ? 0 : 4;
}
