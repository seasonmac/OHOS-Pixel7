// Query the actual VDI factory and vtable without uploading or playing an effect.
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include "ivibrator_interface_vdi.h"

using namespace OHOS::HDI::Vibrator::V1_1;

int main(int argc, char **argv)
{
    if (argc != 3 || (strcmp(argv[2], "control") && strcmp(argv[2], "presets"))) return 1;
    bool presets = !strcmp(argv[2], "presets");
    void *handle = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        puts(dlerror());
        return 2;
    }
    auto desc = static_cast<HdfVdiBase **>(dlsym(handle, "hdfVdiDesc"));
    if (!desc || !*desc || (*desc)->moduleVersion != 1 || strcmp((*desc)->moduleName, "vibrator_service")) return 3;
    auto *base = *desc;
    auto *wrapper = reinterpret_cast<VdiWrapperVibrator *>(base);
    for (int round = 0; round < 2; ++round) {
        if (wrapper->vibratorModule || base->CreateVdiInstance(base) != 0) return 4;
        auto *device = wrapper->vibratorModule;
        if (!device || device->Init() != 0) return 5;
        std::vector<HdfVibratorInfoVdi> list;
        if (device->GetVibratorInfo(list) != 0 || list.size() != 1 || list[0].vibratorId != 1) return 6;
        struct Case { const char *name; int duration; };
        for (const Case &item : {Case{"soft",48}, Case{"hard",72}, Case{"sharp",24}, Case{"panther_unknown",0}}) {
            HdfEffectInfoVdi info{999, true};
            if (device->GetEffectInfo(std::string("haptic.effect.") + item.name, info)) return 7;
            printf("round=%d %s supported=%d duration=%d\n", round, item.name, info.isSupportEffect, info.duration);
            int expected = presets ? item.duration : 0;
            if (info.duration != expected || info.isSupportEffect != (expected != 0)) return 8;
        }
        if (base->DestoryVdiInstance(base) || wrapper->vibratorModule) return 9;
    }
    if (dlclose(handle)) return 10;
    puts("VDI_OK");
}
