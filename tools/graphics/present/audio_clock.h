// Optional, silent OHAudio clock for the synthetic 60 fps scanout probe.
#include <ohaudio/native_audiostreambuilder.h>
#include <ohaudio/native_audiorenderer.h>

typedef struct {
  OH_AudioStreamBuilder *builder;
  OH_AudioRenderer *renderer;
  bool started;
  bool pending;
  pthread_t worker;
} SilentClock;

static OH_AudioData_Callback_Result silence(OH_AudioRenderer *renderer,
    void *context, void *buffer, int32_t size) {
  (void)renderer;
  (void)context;
  if (!buffer || size <= 0 || size % 4)
    return AUDIO_DATA_CALLBACK_RESULT_INVALID;
  memset(buffer, 0, size);
  return AUDIO_DATA_CALLBACK_RESULT_VALID;
}

static int prepareClock(SilentClock *c) {
  CHECK(OH_AudioStreamBuilder_Create(&c->builder, AUDIOSTREAM_TYPE_RENDERER));
  CHECK(OH_AudioStreamBuilder_SetSamplingRate(c->builder, 48000));
  CHECK(OH_AudioStreamBuilder_SetChannelCount(c->builder, 2));
  CHECK(OH_AudioStreamBuilder_SetSampleFormat(c->builder, AUDIOSTREAM_SAMPLE_S16LE));
  CHECK(OH_AudioStreamBuilder_SetRendererInfo(c->builder, AUDIOSTREAM_USAGE_MUSIC));
  CHECK(OH_AudioStreamBuilder_SetRendererWriteDataCallback(c->builder, silence, NULL));
  CHECK(OH_AudioStreamBuilder_GenerateRenderer(c->builder, &c->renderer));
  return 0;
done:
  return -1;
}

static void *startAudio(void *opaque) {
  SilentClock *c = opaque;
  c->started = OH_AudioRenderer_Start(c->renderer) == AUDIOSTREAM_SUCCESS;
  return NULL;
}

static int launchAudio(SilentClock *c) {
#if AUDIO_ASYNC
  if (pthread_create(&c->worker, NULL, startAudio, c)) return -1;
  c->pending = true;
  return 0;
#else
  startAudio(c);
  return c->started ? 0 : -1;
#endif
}

static int awaitAudio(SilentClock *c) {
  if (!c->pending) return 0;
  if (pthread_join(c->worker,NULL)) return -1;
  c->pending = false;
  return c->started ? 0 : -1;
}

static int readClock(SilentClock *c, unsigned frame) {
  CHECK(awaitAudio(c));
  int64_t position, stamp, written;
  uint32_t underruns;
  CHECK(OH_AudioRenderer_GetTimestamp(c->renderer, CLOCK_MONOTONIC, &position, &stamp));
  CHECK(OH_AudioRenderer_GetFramesWritten(c->renderer, &written));
  CHECK(OH_AudioRenderer_GetUnderflowCount(c->renderer, &underruns));
  LOG("audio=%{public}u pos=%{public}lld ns=%{public}lld written=%{public}lld under=%{public}u",
      frame, (long long)position, (long long)stamp, (long long)written, underruns);
  return 0;
done:
  return -1;
}

static int releaseClock(SilentClock *c) {
  int rc = awaitAudio(c);
  if (c->started && OH_AudioRenderer_Stop(c->renderer)) rc = -1;
  if (c->renderer && OH_AudioRenderer_Release(c->renderer)) rc = -1;
  if (c->builder && OH_AudioStreamBuilder_Destroy(c->builder)) rc = -1;
  *c = (SilentClock){0};
  return rc;
}
