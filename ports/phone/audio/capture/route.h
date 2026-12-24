// Included in the OHOS ALSA capture implementation only.
#include <stdatomic.h>
#include <pthread.h>

static atomic_bool g_pantherMuted;
static pthread_mutex_t g_pantherLock = PTHREAD_MUTEX_INITIALIZER;
static struct AlsaCapture *g_pantherOwner;

static int PantherControl(snd_ctl_t **ctl)
{
    snd_config_t *cfg = NULL;
    const char spec[] = "ctl.panther { type hw card 0 }";
    int ret = snd_config_load_string(&cfg, spec, sizeof(spec) - 1);
    if (ret < 0) return ret;
    ret = snd_ctl_open_lconf(ctl, "panther", 0, cfg);
    snd_config_delete(cfg);
    return ret;
}

static int PantherCaptureOpen(snd_pcm_t **pcm)
{
    snd_config_t *cfg = NULL;
    const char spec[] = "pcm.panther { type hw card 0 device 8 }";
    int ret = snd_config_load_string(&cfg, spec, sizeof(spec) - 1);
    if (ret < 0) return ret;
    ret = snd_pcm_open_lconf(pcm, "panther", SND_PCM_STREAM_CAPTURE, SND_PCM_NONBLOCK, cfg);
    snd_config_delete(cfg);
    return ret;
}

// Only change this endpoint's internal mic switch. Never touch codec gain or call routes.
static int PantherSwitch(bool enable)
{
    snd_ctl_t *ctl = NULL;
    snd_ctl_elem_value_t *value;
    snd_ctl_elem_value_alloca(&value);
    snd_ctl_elem_value_set_interface(value, SND_CTL_ELEM_IFACE_MIXER);
    snd_ctl_elem_value_set_name(value, "EP1 TX Mixer INTERNAL_MIC_TX");
    if (PantherControl(&ctl) < 0) return HDF_FAILURE;
    int ret = snd_ctl_elem_read(ctl, value);
    if (ret >= 0 && enable && snd_ctl_elem_value_get_boolean(value, 0)) {
        snd_ctl_close(ctl);
        return HDF_ERR_DEVICE_BUSY;
    }
    if (ret >= 0 && !!snd_ctl_elem_value_get_boolean(value, 0) != enable) {
        snd_ctl_elem_value_set_boolean(value, 0, enable);
        ret = snd_ctl_elem_write(ctl, value);
    }
    if (ret >= 0) ret = snd_ctl_elem_read(ctl, value);
    snd_ctl_close(ctl);
    return ret >= 0 && !!snd_ctl_elem_value_get_boolean(value, 0) == enable ? HDF_SUCCESS : HDF_FAILURE;
}

static int PantherMicRoute(struct AlsaCapture *capture, bool enable)
{
    int ret = HDF_SUCCESS;
    pthread_mutex_lock(&g_pantherLock);
    if (g_pantherOwner && g_pantherOwner != capture) {
        ret = HDF_ERR_DEVICE_BUSY;
    } else if (enable != (g_pantherOwner != NULL)) {
        ret = PantherSwitch(enable);
        if (ret == HDF_SUCCESS) g_pantherOwner = enable ? capture : NULL;
    }
    pthread_mutex_unlock(&g_pantherLock);
    return ret;
}

int32_t CaptureGetSceneDev(enum AudioCategory scene)
{
    (void)scene;
    return -1; // enumerate from first PCM, filter on card, device and endpoint name
}

int32_t CaptureOverrideFunc(struct AlsaCapture *captureIns)
{
    return captureIns && !strcmp(captureIns->soundCard.devName, "hw:0,8") ? HDF_SUCCESS : HDF_FAILURE;
}
