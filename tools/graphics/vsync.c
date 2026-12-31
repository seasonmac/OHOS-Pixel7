#include <stdbool.h>
#include <native_vsync/native_vsync.h>
#include <semaphore.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

enum { N = 241 };
static long long stamps[N], arrivals[N];
static int count;
static sem_t done;

static void frame(long long stamp, void *data)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now)) {
        sem_post(&done);
        return;
    }
    stamps[count] = stamp;
    arrivals[count] = now.tv_sec * 1000000000LL + now.tv_nsec;
    if (++count == N || OH_NativeVSync_RequestFrame(data, frame, data)) sem_post(&done);
}

int main(void)
{
    alarm(12);
    setbuf(stdout, NULL);
    if (sem_init(&done, 0, 0)) return 1;
    OH_NativeVSync *vs = OH_NativeVSync_Create("PantherCadence", 14);
    if (!vs || OH_NativeVSync_RequestFrame(vs, frame, vs)) return 2;
    if (sem_wait(&done) || count != N) return 3;
    long long period;
    if (OH_NativeVSync_GetPeriod(vs, &period)) return 4;
    OH_NativeVSync_Destroy(vs);
    sem_destroy(&done);
    printf("period %lld\n", period);
    for (int i = 0; i < N; i++) printf("tick %lld %lld\n", stamps[i], arrivals[i]);
    return 0;
}
