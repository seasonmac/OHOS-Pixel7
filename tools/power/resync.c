// panther OHOS 7.0.0.39 only. Match DMS to an already-off panel before normal wakeup.
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
int main(int argc, char **argv) {
#ifdef PANTHER_WAKE_TEST
    bool test = argc == 2 && !strcmp(argv[1], "request-on");
#else
    const bool test = false;
#endif
    if (!test && (argc != 2 || (strcmp(argv[1],"query") && strcmp(argv[1],"sync-off")))) return 1;
    void *dm = dlopen("/system/lib64/libdm.z.so", RTLD_NOW);
    if (!dm) { puts(dlerror()); return 2; }
    void *(*instance)(void) = dlsym(dm, "_ZN4OHOS5Rosen21DisplayManagerAdapter11GetInstanceEv");
    uint32_t (*get)(void *, uint64_t) = dlsym(dm, "_ZN4OHOS5Rosen21DisplayManagerAdapter15GetDisplayStateEm");
    bool (*set)(void *, uint32_t) = dlsym(dm, "_ZN4OHOS5Rosen21DisplayManagerAdapter15SetDisplayStateENS0_12DisplayStateE");
    if (!instance || !get || !set) return 3;
    void *obj = instance();
    if (!obj) return 4;
    uint32_t state = get(obj, 0);
    printf("dms=%u\n",state);
    if (!strcmp(argv[1], "query")) {
        void *(*screens)(void) = dlsym(dm, "_ZN4OHOS5Rosen20ScreenManagerAdapter11GetInstanceEv");
        uint32_t (*powerState)(void *, uint64_t) =
            dlsym(dm, "_ZN4OHOS5Rosen20ScreenManagerAdapter14GetScreenPowerEm");
        if (!screens || !powerState) return 7;
        void *screen = screens();
        if (!screen) return 8;
        printf("rs_power=%u\n", powerState(screen, 0));
        return 0;
    }
    int power = -1;
    FILE *f = fopen("/sys/class/backlight/panel0-backlight/bl_power","r");
    if (!f || fscanf(f,"%d",&power)!=1 || power!=4 || state!=(test ? 1u : 2u)) return 5;
    fclose(f);
    int result = set(obj, test ? 2 : 1);
    printf("request=%s result=%d dms=%u\n", test ? "on" : "off", result, get(obj,0));
    fflush(stdout);
    _Exit(result ? 0 : 6);
}
