// Read-only six-second sample using the public OpenHarmony sensor API.
#include <sensors/oh_sensor.h>
#include <inttypes.h>
#include <stdio.h>
#include <unistd.h>

static void sample(Sensor_Event *event)
{
    Sensor_Type type;
    int64_t timestamp;
    float *v = NULL;
    uint32_t n = 0;
    if (OH_SensorEvent_GetType(event, &type) ||
        OH_SensorEvent_GetTimestamp(event, &timestamp) ||
        OH_SensorEvent_GetData(event, &v, &n) || !v) return;
#ifdef PANEL_SWEEP
    if (type != SENSOR_TYPE_AMBIENT_LIGHT || n != 3) return;
    FILE *f = fopen("/sys/class/backlight/panel0-backlight/actual_brightness", "r");
    int panel = -1;
    if (f) {
        if (fscanf(f, "%d", &panel) != 1) panel = -1;
        fclose(f);
    }
    printf("als %" PRId64 " %d %.7f\n", timestamp, panel, v[0]);
#elif defined(OPTICAL)
    if ((type == SENSOR_TYPE_PROXIMITY && n == 1) || (type == SENSOR_TYPE_AMBIENT_LIGHT && n == 3)) {
        printf("sample %d %" PRId64 " %u %.7f\n", type, timestamp, n, v[0]);
    }
#else
    if (n < 3) return;
    printf("sample %d %" PRId64 " %.7f %.7f %.7f\n", type, timestamp, v[0], v[1], v[2]);
#endif
}

int main(void)
{
    setbuf(stdout, NULL);
    uint32_t count = 0;
    if (OH_Sensor_GetInfos(NULL, &count) || !count || count > 128) return 1;
    Sensor_Info **infos = OH_Sensor_CreateInfos(count);
    if (!infos || OH_Sensor_GetInfos(infos, &count)) return 2;
    for (uint32_t i = 0; i < count; i++) {
        Sensor_Type type;
        char name[128] = {0};
        uint32_t size = sizeof(name);
        if (OH_SensorInfo_GetType(infos[i], &type) || OH_SensorInfo_GetName(infos[i], name, &size)) return 3;
        printf("sensor %d %.127s\n", type, name);
    }
    OH_Sensor_DestroyInfos(infos, count);
#ifdef PANEL_SWEEP
    Sensor_Type types[] = {SENSOR_TYPE_AMBIENT_LIGHT};
#elif defined(OPTICAL)
    Sensor_Type types[] = {SENSOR_TYPE_AMBIENT_LIGHT, SENSOR_TYPE_PROXIMITY};
#else
    Sensor_Type types[] = {SENSOR_TYPE_ACCELEROMETER, SENSOR_TYPE_GYROSCOPE,
        SENSOR_TYPE_GRAVITY, SENSOR_TYPE_MAGNETIC_FIELD};
#endif
    enum { N = sizeof(types) / sizeof(types[0]) };
    Sensor_SubscriptionId *ids[N];
    Sensor_Subscriber *users[N];
    Sensor_SubscriptionAttribute *attr = OH_Sensor_CreateSubscriptionAttribute();
    if (!attr || OH_SensorSubscriptionAttribute_SetSamplingInterval(attr, 50000000)) return 4;
    int active[N] = {0};
    int result = 0;
    for (int i = 0; i < N; i++) {
        ids[i] = OH_Sensor_CreateSubscriptionId();
        users[i] = OH_Sensor_CreateSubscriber();
        if (!ids[i] || !users[i] || OH_SensorSubscriptionId_SetType(ids[i], types[i]) ||
            OH_SensorSubscriber_SetCallback(users[i], sample)) return 5;
        int rc = OH_Sensor_Subscribe(ids[i], attr, users[i]);
        printf("activate %d %d\n", types[i], rc);
        active[i] = !rc;
        if (rc) result = 6;
    }
#ifdef PANEL_SWEEP
    sleep(22);
#else
    sleep(6);
#endif
    for (int i = 0; i < N; i++) {
        if (active[i]) {
            int rc = OH_Sensor_Unsubscribe(ids[i], users[i]);
            printf("unsubscribe %d %d\n", types[i], rc);
            if (rc) { result = 7; continue; }
        }
        OH_Sensor_DestroySubscriber(users[i]);
        OH_Sensor_DestroySubscriptionId(ids[i]);
    }
    OH_Sensor_DestroySubscriptionAttribute(attr);
    return result;
}
