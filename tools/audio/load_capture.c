// Resolve HDI entry points only. No audio operations are invoked.
#include <dlfcn.h>
#include <stdio.h>

int main(void)
{
    void *lib = dlopen("./libaudio_capture_adapter.z.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "%s\n", dlerror());
        return 1;
    }
    const char *symbols[] = {"AudioBindService", "AudioCloseService", "AudioInterfaceLibModeCapture"};
    for (unsigned i = 0; i < sizeof(symbols) / sizeof(*symbols); ++i) {
        if (!dlsym(lib, symbols[i])) {
            fprintf(stderr, "%s\n", dlerror());
            return 2;
        }
        puts(symbols[i]);
    }
    return dlclose(lib) != 0;
}
