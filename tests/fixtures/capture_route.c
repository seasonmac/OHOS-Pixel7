// Fault-injection ALSA controls. No system audio devices or libraries used.
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { HDF_SUCCESS=0, HDF_FAILURE=-1, HDF_ERR_DEVICE_BUSY=-2,
       SND_CTL_ELEM_IFACE_MIXER=1, SND_PCM_STREAM_CAPTURE=2, SND_PCM_NONBLOCK=4 };
enum AudioCategory { MIC };
typedef int snd_config_t, snd_ctl_t, snd_pcm_t, snd_ctl_elem_value_t;
struct AlsaCapture { struct { const char *devName; int *pcmHandle; bool mmapFlag; } soundCard; };
static int drops, drop_result;
static int snd_pcm_drop(int *pcm) {
    if (!pcm) return -1;
    drops++;
    return drop_result;
}
static int control, opened, reads, writes, fail_read, fail_off;
#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "failed: %s\n", #expr); return 1; } } while (0)
#define snd_ctl_elem_value_alloca(p) int storage=0; *(p)=&storage
#define snd_ctl_elem_value_set_interface(p,i) ((void)(p))
#define snd_ctl_elem_value_set_name(p,name) ((void)(p))
#define snd_ctl_elem_value_get_boolean(p,i) (*(p))
#define snd_ctl_elem_value_set_boolean(p,i,v) (*(p)=(v))
#define snd_config_load_string(p,s,n) (*(p)=&control, (void)(s), 0)
#define snd_config_delete(p) ((void)(p))
#define snd_ctl_open_lconf(p,n,f,c) (*(p)=&control, ++opened, 0)
#define snd_ctl_close(p) ((void)(p), --opened)
#define snd_pcm_open_lconf(p,n,s,f,c) (*(p)=&control, 0)

static int snd_ctl_elem_read(snd_ctl_t *ctl, int *v) {
    if (++reads == fail_read) return -1;
    *v = *ctl;
    return 0;
}
static int snd_ctl_elem_write(snd_ctl_t *ctl, int *v) {
    ++writes;
    if (!*v && fail_off > 0) { --fail_off; return -1; }
    *ctl = *v;
    return 1;
}
#include "route.h"

int main(void) {
    struct AlsaCapture a = {{"hw:0,8", &control, true}}, b = {{"hw:0,8", &control, true}};
    snd_pcm_t *pcm;
    CHECK(PantherCaptureOpen(&pcm) == 0 && pcm == &control);
    CHECK(!atomic_load(&g_pantherMuted));
    control = 1;
    CHECK(PantherMicRoute(&a, true) == HDF_ERR_DEVICE_BUSY);
    CHECK(PantherMicRoute(&a, false) == HDF_SUCCESS && control && !writes);
    control = 0;
    fail_read = reads + 1;
    CHECK(PantherMicRoute(&a, true) == HDF_FAILURE && !writes);
    fail_read = reads + 2;
    CHECK(PantherMicRoute(&a, true) == HDF_FAILURE);
    CHECK(!control && !g_pantherOwner && !opened);
    CHECK(PantherMicRoute(&a, true) == HDF_SUCCESS && control);
    int before = writes;
    CHECK(PantherMicRoute(&a, true) == HDF_SUCCESS && writes == before);
    CHECK(PantherMicRoute(&b, false) == HDF_ERR_DEVICE_BUSY && control);
    CHECK(PantherMicRoute(&b, true) == HDF_ERR_DEVICE_BUSY && control);
    CHECK(PantherMicRoute(&a, false) == HDF_SUCCESS && !control);
    CHECK(!a.soundCard.mmapFlag && drops == 1);
    CHECK(PantherMicRoute(&a, false) == HDF_SUCCESS && drops == 1);
    CHECK(PantherMicRoute(&b, true) == HDF_SUCCESS && control);
    CHECK(PantherMicRoute(&b, false) == HDF_SUCCESS && !control && !opened);
    CHECK(PantherMicRoute(&a, true) == HDF_SUCCESS);
    CHECK(PantherMicClose(&b) == HDF_SUCCESS && control);
    fail_off = 1;
    CHECK(PantherMicRoute(&a, false) == HDF_SUCCESS && !control);
    CHECK(PantherMicRoute(&a, true) == HDF_SUCCESS);
    fail_off = 4;
    CHECK(PantherMicRoute(&a, false) == HDF_FAILURE && control);
    CHECK(PantherMicRoute(&a, true) == HDF_ERR_DEVICE_BUSY);
    CHECK(PantherMicClose(&a) == HDF_FAILURE && !g_pantherOwner);
    CHECK(PantherMicRoute(&b, true) == HDF_ERR_DEVICE_BUSY && control);
    control = 0; // hardware cleared independently
    fail_read = reads + 2;
    fail_off = 2;
    CHECK(PantherMicRoute(&b, true) == HDF_FAILURE && control);
    CHECK(PantherMicClose(&b) == HDF_SUCCESS && !control && !opened);
    CHECK(PantherMicRoute(&b, true) == HDF_SUCCESS);
    drop_result = -1;
    CHECK(PantherMicRoute(&b, false) == HDF_FAILURE && !control && !g_pantherOwner);
    puts("MIC_ROUTE_OK");
    return 0;
}
