// Short OFF -> ON -> OFF trial for the panther development image.
#include "display_power_mgr_client.h"
#include <cstdio>
#include <cstring>
#include <unistd.h>

using OHOS::DisplayPowerMgr::DisplayPowerMgrClient;

static int Panel()
{
    FILE *f = fopen("/sys/class/backlight/panel0-backlight/actual_brightness", "r");
    if (!f) return -1;
    int level = -1;
    if (fscanf(f, "%d", &level) != 1) level = -1;
    fclose(f);
    return level;
}

int main(int argc, char **argv)
{
    setbuf(stdout, nullptr);
    auto &client = DisplayPowerMgrClient::GetInstance();
    const auto original = client.GetBrightness();
    const int panel = Panel();
    auto sample = [&](int t) {
        printf("t=%d auto=%d setting=%u device=%u panel=%d\n", t,
            client.IsAutoAdjustBrightness(), client.GetBrightness(), client.GetDeviceBrightness(), Panel());
    };
    sample(-1);
    if (argc == 1) return 0;
    if (argc != 2 || strcmp(argv[1], "--trial") || original < 1 || original > 255 ||
        panel <= 0 || client.IsAutoAdjustBrightness() || client.GetDeviceBrightness() != original) return 2;
    bool started = client.AutoAdjustBrightness(true);
    printf("enable=%d\n", started);
    if (started) {
        for (int i = 0; i < 12; i++) {
            sleep(1);
            sample(i + 1);
        }
    }
    if (started || client.IsAutoAdjustBrightness()) {
        if (!client.AutoAdjustBrightness(false)) printf("disable failed\n");
        sleep(1);
        if (client.GetBrightness() != original || client.GetDeviceBrightness() != original) {
            printf("restore=%d\n", client.SetBrightness(original));
        }
        sleep(2);
    }
    sample(0);
    if (client.IsAutoAdjustBrightness() || client.GetBrightness() != original ||
        client.GetDeviceBrightness() != original || Panel() != panel) return 3;
    return started ? 0 : 4;
}
