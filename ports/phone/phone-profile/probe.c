#define _GNU_SOURCE
#include <pthread.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>

static void *inspect(void *unused)
{
    pthread_attr_t a;
    size_t size = 0, guard = 0;
    if (pthread_getattr_np(pthread_self(), &a)) return (void *)1;
    int err = pthread_attr_getstacksize(&a, &size) || pthread_attr_getguardsize(&a, &guard);
    pthread_attr_destroy(&a);
    printf("pthread stack=%zu guard=%zu\n", size, guard);
    return (void *)(uintptr_t)(err || !guard || size < 1048576);
}

int main(void)
{
    pthread_t thread;
    void *failed;
    if (pthread_create(&thread, NULL, inspect, NULL) || pthread_join(thread, &failed)) return 2;
    void *h = dlopen("libbegetutil.z.so", RTLD_NOW);
    if (!h) { puts(dlerror()); return 3; }
    const char *names[] = {"GetDeviceType", "GetDistributionOSName", "GetDistributionOSVersion",
        "GetDistributionOSApiName", "GetDistributionOSReleaseType", NULL};
    for (int i = 0; names[i]; i++) {
        const char *(*get)(void) = dlsym(h, names[i]);
        if (!get) return 4;
        printf("%s=%s\n", names[i], get());
    }
    int (*api)(void) = dlsym(h, "GetDistributionOSApiVersion");
    if (!api) return 5;
    printf("API=%d\n", api());
    return failed ? 1 : 0;
}
