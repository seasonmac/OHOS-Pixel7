#include "sensor_agent.h"
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <unistd.h>

static void Sample(SensorEvent *event)
{
    if (!event || event->dataLen < 12 || !event->data) return;
    float values[3];
    memcpy(values, event->data, sizeof(values));
    printf("sample %d %lld %.7f %.7f %.7f\n", event->sensorTypeId,
        (long long)event->timestamp, values[0], values[1], values[2]);
}

// Test-only native client. Request only the two motion permissions.
static bool PrepareTestClient()
{
    struct Params {
        int32_t dcapsNum, permsNum, aclsNum;
        const char **dcaps, **perms, **acls;
        const char *name, *apl;
        int32_t uid;
    };
    auto native = dlopen("libnativetoken_shared.z.so", RTLD_NOW);
    auto proc = dlopen("libtokensetproc_shared.z.so", RTLD_NOW);
    auto sdk = dlopen("libaccesstoken_sdk.z.so", RTLD_NOW);
    if (!native || !proc || !sdk) return false;
    auto get = reinterpret_cast<uint64_t (*)(Params *)>(dlsym(native, "GetAccessTokenId"));
    auto set = reinterpret_cast<int (*)(uint64_t)>(dlsym(proc, "SetSelfTokenID"));
    auto reload = reinterpret_cast<int (*)()>(dlsym(sdk,
        "_ZN4OHOS8Security11AccessToken14AccessTokenKit21ReloadNativeTokenInfoEv"));
    if (!get || !set || !reload) return false;
    const char *perms[] = {"ohos.permission.ACCELEROMETER", "ohos.permission.GYROSCOPE"};
    Params p{0, 2, 0, nullptr, perms, nullptr, "PantherSensorValidation", "normal", static_cast<int32_t>(getuid())};
    auto token = get(&p);
    return token && !set(token) && !reload();
}

int main(int argc, char **argv)
{
    setbuf(stdout, nullptr);
    if (argc == 2 && !strcmp(argv[1], "--native-test") && !PrepareTestClient()) return 6;
    auto lib = dlopen("libsensor_agent.z.so", RTLD_NOW);
    if (!lib) { puts(dlerror()); return 1; }
#define GET(name) auto name##Fn = reinterpret_cast<decltype(&name)>(dlsym(lib, #name)); if (!name##Fn) return 2
    GET(GetAllSensors);
    GET(SubscribeSensor);
    GET(SetBatch);
    GET(ActivateSensor);
    GET(DeactivateSensor);
    GET(UnsubscribeSensor);
    SensorInfo *info = nullptr;
    int count = 0;
    if (GetAllSensorsFn(&info, &count)) return 3;
    for (int i = 0; i < count; ++i) {
        printf("sensor %d %s\n", info[i].sensorTypeId, info[i].sensorName);
        if (!strcmp(info[i].sensorName, "sensor_test")) return 4;
    }
    int types[] = {1, 2, 257, 6};
    SensorUser users[4]{};
    bool ok = true;
    for (int i = 0; i < 4; ++i) {
        auto &user = users[i];
        snprintf(user.name,sizeof(user.name),"USFValidation%d",i);
        user.callback = Sample;
        int t = types[i];
        int rc = SubscribeSensorFn(t,&user);
        if (!rc) rc = SetBatchFn(t,&user,50000000,0);
        if (!rc) rc = ActivateSensorFn(t,&user);
        printf("activate %d %d\n", t,rc);
        if (rc) ok = false;
    }
    sleep(6);
    for (int i=0;i<4;++i) {
        int d = DeactivateSensorFn(types[i],&users[i]);
        int u = UnsubscribeSensorFn(types[i],&users[i]);
        printf("stop %d %d %d\n",types[i],d,u);
        if (d || u) ok=false;
    }
    return ok ? 0 : 5;
}
