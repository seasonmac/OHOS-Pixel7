// Exercise OHAudio scheduling without audible output, gain changes or microphone access.
#include <ohaudio/native_audiostreambuilder.h>
#include <ohaudio/native_audiorenderer.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static atomic_uint callbacks;
static atomic_uint frames;

static OH_AudioData_Callback_Result fill(OH_AudioRenderer *renderer, void *context,
    void *buffer, int32_t size)
{
    (void)renderer;
    (void)context;
    if (!buffer || size <= 0 || size % 4) return AUDIO_DATA_CALLBACK_RESULT_INVALID;
    memset(buffer, 0, size);
    atomic_fetch_add(&callbacks, 1);
    atomic_fetch_add(&frames, size / 4);
    return AUDIO_DATA_CALLBACK_RESULT_VALID;
}

#define CHECK(call) do { int rc = (call); if (rc) { \
    fprintf(stderr, "%s returned %d\n", #call, rc); goto cleanup; } } while (0)

int main(void)
{
    setbuf(stdout, NULL);
    alarm(20);
    OH_AudioStreamBuilder *builder = NULL;
    OH_AudioRenderer *renderer = NULL;
    int result = 1;
    int running = 0;
    CHECK(OH_AudioStreamBuilder_Create(&builder, AUDIOSTREAM_TYPE_RENDERER));
    CHECK(OH_AudioStreamBuilder_SetSamplingRate(builder, 48000));
    CHECK(OH_AudioStreamBuilder_SetChannelCount(builder, 2));
    CHECK(OH_AudioStreamBuilder_SetSampleFormat(builder, AUDIOSTREAM_SAMPLE_S16LE));
    CHECK(OH_AudioStreamBuilder_SetRendererInfo(builder, AUDIOSTREAM_USAGE_MUSIC));
    CHECK(OH_AudioStreamBuilder_SetRendererWriteDataCallback(builder, fill, NULL));
    CHECK(OH_AudioStreamBuilder_GenerateRenderer(builder, &renderer));
    CHECK(OH_AudioRenderer_Start(renderer));
    running = 1;
    int64_t prevPos = -1, prevTime = -1, prevWritten = -1;
    unsigned prevCalls = 0;
    for (int i = 0; i < 6; i++) {
        sleep(1);
        int64_t written, pos, stamp;
        uint32_t underruns;
        CHECK(OH_AudioRenderer_GetFramesWritten(renderer, &written));
        CHECK(OH_AudioRenderer_GetTimestamp(renderer, CLOCK_MONOTONIC, &pos, &stamp));
        CHECK(OH_AudioRenderer_GetUnderflowCount(renderer, &underruns));
        unsigned calls = atomic_load(&callbacks);
        printf("callbacks=%u frames=%u written=%" PRId64 " position=%" PRId64
            " timestamp=%" PRId64 " underruns=%u\n", calls, atomic_load(&frames),
            written, pos, stamp, underruns);
        if (calls <= prevCalls || pos <= prevPos || stamp <= prevTime ||
            written <= prevWritten || underruns) goto cleanup;
        prevCalls = calls;
        prevPos = pos;
        prevTime = stamp;
        prevWritten = written;
    }
    result = 0;
cleanup:
    if (running && OH_AudioRenderer_Stop(renderer)) result = 2;
    if (renderer && OH_AudioRenderer_Release(renderer)) result = 3;
    if (builder && OH_AudioStreamBuilder_Destroy(builder)) result = 4;
    return result;
}
