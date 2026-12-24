// OpenHarmony wifi/interfaces/kits/c/wifi_device.h, C ABI on the panther system.
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <time.h>

extern int IsWifiActive(void);
extern int EnableWifi(void);
extern int DisableWifi(void);

// wifi_linked_info.h on the OHOS 7 panther image. Never log network identifiers.
typedef struct {
    char ssid[33];
    unsigned char bssid[6];
    int rssi, band, frequency, connState;
    unsigned short disconnectedReason;
    unsigned int ipAddress, wifiStandard;
    int maxSupportedRxLinkSpeed, maxSupportedTxLinkSpeed, rxLinkSpeed, txLinkSpeed, channelWidth;
} WifiLinkedInfo;
extern int GetLinkedInfo(WifiLinkedInfo *);
_Static_assert(sizeof(WifiLinkedInfo) == 88, "check SDK layout");

static void event(const char *name)
{
    struct timespec now;
    clock_gettime(CLOCK_BOOTTIME, &now);
    printf("%ld.%03ld %s\n", (long)now.tv_sec, now.tv_nsec/1000000, name);
}

static int monitor(void)
{
    alarm(65);
    setbuf(stdout, NULL);
    WifiLinkedInfo before = {0};
    int rc = GetLinkedInfo(&before);
    if (rc || before.connState != 1) {
        printf("not_connected rc=%d state=%d\n", rc, before.connState);
        return 3;
    }
    event("associated");
    int lost = 0;
    for (int i = 0; i < 550; ++i) {
        usleep(100000);
        WifiLinkedInfo now = {0};
        rc = GetLinkedInfo(&now);
        if (!lost && !rc && now.connState == 0) {
            event("disconnected");
            lost = 1;
        }
        if (!lost && IsWifiActive() == 0) {
            event("radio_off");
            lost = 1;
        }
        if (lost && !rc && now.connState == 1 && IsWifiActive() == 1) {
            event("reassociated");
            static const unsigned char zero[6] = {0};
            static const unsigned char redacted[6] = {2};
            if (!memcmp(before.bssid, zero, 6) || !memcmp(before.bssid, redacted, 6))
                puts("unknown_ap");
            else puts(memcmp(before.bssid, now.bssid, 6) ? "different_ap" : "same_ap");
            return 0;
        }
    }
    return 4;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    alarm(10);
    if (!strcmp(argv[1], "monitor")) return monitor();
    if (!strcmp(argv[1], "state")) {
        printf("active=%d\n", IsWifiActive());
        return 0;
    }
    int rc;
    if (!strcmp(argv[1], "enable")) rc = EnableWifi();
    else if (!strcmp(argv[1], "disable")) rc = DisableWifi();
    else return 2;
    printf("%s=%d\n", argv[1], rc);
    return rc != 0;
}
