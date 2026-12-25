// Check dynamic relocation with no device nodes, system mounts or HAL calls.
#include <dlfcn.h>
#include <grp.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    const int camera = strcmp(argv[1], "camera") == 0;
    if (!camera && strcmp(argv[1], "goodix") != 0) return 3;
    const char *lib = camera ? "liblyric_hwl.so" : "libgf_hal.so";
    const char *sym = camera ? "CreateCameraProviderHwl" : "_ZN6goodix10HalContext4initEv";
    alarm(10);
    if (chroot(".") || chdir("/") || setgroups(0, NULL) ||
        setgid(65534) || setuid(65534) || !access("/dev", F_OK)) {
        perror("isolation");
        return 4;
    }
    void *h = dlopen(lib, RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        fprintf(stderr, "%s: %s\n", lib, dlerror());
        return 5;
    }
    Dl_info info;
    void *address = dlsym(h, sym);
    if (!address || !dladdr(address, &info) || !info.dli_fname) return 6;
    const char *base = strrchr(info.dli_fname, '/');
    if (strcmp(base ? base+1 : info.dli_fname, lib)) return 7;
    printf("relocated=%s uid=%u entry_called=0\n", lib, (unsigned)getuid());
    fflush(stdout);
    _exit(0);
}
