// Included in the OHOS ALSA capture implementation only.
#include <stdatomic.h>
#include <pthread.h>

static atomic_bool g_pantherMuted;
static pthread_mutex_t g_pantherLock = PTHREAD_MUTEX_INITIALIZER;
static struct AlsaCapture *g_pantherOwner;
// Keep a failed stop retryable, without treating the stream as active.
static bool g_pantherStopping;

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
static int PantherSwitch(bool enable, bool *applied)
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
        if (ret >= 0 && applied) *applied = true;
    }
    if (ret >= 0) ret = snd_ctl_elem_read(ctl, value);
    snd_ctl_close(ctl);
    return ret >= 0 && !!snd_ctl_elem_value_get_boolean(value, 0) == enable ? HDF_SUCCESS : HDF_FAILURE;
}

// Call with g_pantherLock held. A close must not leave a pointer into
// g_alsaCaptureList, even when the driver cannot confirm the hardware state.
static int PantherReleaseLocked(bool closing)
{
    int ret = PantherSwitch(false, NULL);
    if (ret != HDF_SUCCESS) ret = PantherSwitch(false, NULL);
    g_pantherStopping = ret != HDF_SUCCESS && !closing;
    if (!g_pantherStopping) g_pantherOwner = NULL;
    return ret;
}

static int PantherMicRoute(struct AlsaCapture *capture, bool enable)
{
    if (!capture) return HDF_FAILURE;
    int ret = HDF_SUCCESS;
    pthread_mutex_lock(&g_pantherLock);
    if (g_pantherOwner && g_pantherOwner != capture) {
        ret = HDF_ERR_DEVICE_BUSY;
    } else if (!enable && g_pantherOwner) {
        int dropped = 0;
        if (!g_pantherStopping) {
            dropped = snd_pcm_drop(capture->soundCard.pcmHandle);
            // The next interleaved read must prepare and start the PCM again.
            capture->soundCard.mmapFlag = false;
        }
        ret = PantherReleaseLocked(false);
        if (dropped < 0) ret = HDF_FAILURE;
    } else if (enable && g_pantherStopping) {
        ret = HDF_ERR_DEVICE_BUSY;
    } else if (enable && !g_pantherOwner) {
        bool applied = false;
        ret = PantherSwitch(true, &applied);
        if (ret == HDF_SUCCESS) {
            g_pantherOwner = capture;
        } else if (applied) {
            // We changed an idle mixer. A failed readback must undo that
            // change. Never roll back an already-busy or unreadable mixer.
            g_pantherOwner = capture;
            (void)PantherReleaseLocked(false);
        }
    }
    pthread_mutex_unlock(&g_pantherLock);
    return ret;
}

static int PantherMicClose(struct AlsaCapture *capture)
{
    pthread_mutex_lock(&g_pantherLock);
    int ret = capture && g_pantherOwner == capture ? PantherReleaseLocked(true) : HDF_SUCCESS;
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
