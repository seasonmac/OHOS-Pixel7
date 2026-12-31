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

#ifdef STOP_PROBE
static int mapped(const char *expected)
{
    FILE *maps = fopen("/proc/self/maps", "r");
    if (!maps) return 0;
    char line[1024];
    int found = 0;
    while (fgets(line, sizeof(line), maps)) {
        if (!strstr(line, "/libaudio_stream_client.z.so")) continue;
        char *path = strchr(line, '/');
        path[strcspn(path, "\n")] = 0;
        if (strcmp(expected, path)) {
            printf("unexpected %s\n", path);
            found = 0;
            break;
        }
        found++;
    }
    fclose(maps);
    if (found) printf("mapped %s\n", expected);
    return found;
}

int main(int argc, char **argv)
#else
int main(void)
#endif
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
#ifdef TAIL_FRAMES
    CHECK(OH_AudioStreamBuilder_SetFrameSizeInCallback(builder, TAIL_FRAMES));
#endif
    CHECK(OH_AudioStreamBuilder_GenerateRenderer(builder, &renderer));
#ifdef STOP_PROBE
    printf("pid=%d\n", getpid());
    if (argc != 3 || !mapped(argv[1]) || (strcmp(argv[2], "pause") && strcmp(argv[2], "direct"))) goto cleanup;
#endif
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
#ifdef STOP_PROBE
    OH_AudioStream_State state;
    uint32_t finalDrops;
    if (!strcmp(argv[2], "pause")) {
        CHECK(OH_AudioRenderer_Pause(renderer));
        CHECK(OH_AudioRenderer_GetCurrentState(renderer, &state));
        if (state != AUDIOSTREAM_STATE_PAUSED) goto cleanup;
        puts("paused");
    }
    CHECK(OH_AudioRenderer_Stop(renderer));
    running = 0;
    CHECK(OH_AudioRenderer_GetCurrentState(renderer, &state));
    if (state != AUDIOSTREAM_STATE_STOPPED || !mapped(argv[1])) goto cleanup;
    CHECK(OH_AudioRenderer_GetUnderflowCount(renderer, &finalDrops));
    int64_t finalWritten;
    CHECK(OH_AudioRenderer_GetFramesWritten(renderer, &finalWritten));
    printf("final callbacks=%u frames=%u written=%" PRId64 "\n",
        atomic_load(&callbacks), atomic_load(&frames), finalWritten);
    printf("stopped %s drops=%u\n", argv[2], finalDrops);
#endif
    result = 0;
cleanup:
    if (running && OH_AudioRenderer_Stop(renderer)) result = 2;
    if (renderer && OH_AudioRenderer_Release(renderer)) result = 3;
    if (builder && OH_AudioStreamBuilder_Destroy(builder)) result = 4;
    return result;
}
