#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>

#define MIF_DIR "./"
#define MIF_MARKER "./active"
#define APPSPAWN_LOGI(...)
#define APPSPAWN_LOGE(...)
typedef void *TimerHandle;
typedef void *LoopHandle;
static int fail;
static uint64_t expectedMs = 2500;
static void (*expiry)(TimerHandle, void *);
static LoopHandle LE_GetDefaultLoop(void) { return &fail; }
static int LE_CreateTimer(LoopHandle loop, TimerHandle *t, void (*cb)(TimerHandle, void *), void *ctx)
{
    assert(loop && !ctx);
    if (fail == 1) return -1;
    *t = loop;
    expiry = cb;
    return 0;
}
static int LE_StartTimer(LoopHandle loop, TimerHandle t, uint64_t ms, uint64_t repeat)
{
    assert(loop == t && ms == expectedMs && repeat == 1);
    return fail == 2 ? -1 : 0;
}
static void LE_StopTimer(LoopHandle loop, TimerHandle t) { assert(loop == t); expiry = NULL; }

#include "launch_mif.h"

static void set(const char *path, const char *value)
{
    FILE *f = fopen(path, "w");
    assert(f && fputs(value, f) >= 0 && !fclose(f));
}

static int current(void)
{
    int freq = 0;
    FILE *f = fopen("min_freq", "r");
    assert(f && fscanf(f, "%d", &freq) == 1 && !fclose(f));
    return freq;
}

int main(void)
{
    const char *iq = "com.qiyi.video.hmy", *yk = "com.youku.next";
    set("max_freq", "3172000\n");
    set("min_freq", "421000\n");
    LaunchMifTry(iq, "com.qiyi.video.hmy:worker");
    LaunchMifTry(yk, iq);
    LaunchMifTry("com.tencent.videohm", "com.tencent.videohm");
    LaunchMifTry(NULL, iq);
    assert(current() == 421000 && !expiry);
    for (fail = 1; fail <= 2; fail++) {
        LaunchMifTry(yk, yk);
        assert(current() == 421000 && !expiry && access(MIF_MARKER, F_OK));
    }
    fail = 0;
    set("max_freq", "1352000\n");
    LaunchMifTry(iq, iq);
    assert(current() == 421000 && !expiry);
    set("max_freq", "3172000\n");
    set("min_freq", "676000\n");
    LaunchMifTry(iq, iq);
    assert(current() == 676000 && !expiry);
    set("min_freq", "421000\n");
    LaunchMifTry(iq, iq);
    assert(current() == 2288000 && expiry && !access(MIF_MARKER, F_OK));
    LaunchMifTry(yk, yk);
    expiry(&fail, NULL);
    assert(current() == 421000 && access(MIF_MARKER, F_OK));
    set("min_freq", "421000\n");
    LaunchMifTry(yk, yk);
    assert(current() == 2288000);
    set("min_freq", "1014000\n");
    expiry(&fail, NULL);
    assert(current() == 1014000 && access(MIF_MARKER, F_OK));
    set("min_freq", "2288000\n");
    LaunchMifRecover();
    assert(current() == 2288000);
    set(MIF_MARKER, "");
    LaunchMifRecover();
    assert(current() == 421000 && access(MIF_MARKER, F_OK));
    const char *dy = "com.ss.hm.ugc.aweme";
    LaunchMifTry(dy, "com.ss.hm.ugc.aweme:render");
    assert(current() == 421000);
    expectedMs = 5000;
    LaunchMifTry(dy, dy);
    assert(current() == 2288000 && expiry);
    expectedMs = 2500;
    LaunchMifTry(dy, dy); // overlapping launches cannot extend the vote
    expiry(&fail, NULL);
    assert(current() == 421000 && access(MIF_MARKER, F_OK));
    puts("target selection, timer errors, cap, overlap, restore, competing writer and recovery passed");
}
