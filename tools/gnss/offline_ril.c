// Process-local callback endpoint only for CP2A libsitril-gps.so. Never install
// in the global system library path. No modem, IPC, indication or network I/O.
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef void (*Indication)(uint32_t, void *, size_t, uint32_t);
typedef void (*Response)(uint32_t, int, void *, size_t, uint32_t);
_Static_assert(sizeof(size_t) == 8 && sizeof(int) == 4, "CP2A ABI");

enum { UNAVAILABLE = -2, INVALID = -3 };
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static struct {
    int active;
    Indication callback;
} local;

static int valid(const void *handle)
{
    return handle == &local && local.active;
}

// The stock GPS helper calls OpenV2("GpsApi"). Never accept unrelated users.
void *RILC_OpenV2(const char *name)
{
    void *handle = NULL;
    pthread_mutex_lock(&mutex);
    if (name && !strcmp(name, "GpsApi") && !local.active) {
        local.active = 1;
        local.callback = NULL;
        handle = &local;
    }
    pthread_mutex_unlock(&mutex);
    fputs(handle ? "ril_local_open\n" : "ril_open_rejected\n", stderr);
    return handle;
}

void *RILC_Open(void)
{
    return RILC_OpenV2(NULL);
}

int RILC_Close(void *handle)
{
    pthread_mutex_lock(&mutex);
    int ok = valid(handle);
    if (ok) {
        local.callback = NULL;
        local.active = 0;
    }
    pthread_mutex_unlock(&mutex);
    if (ok) fputs("ril_local_close\n", stderr);
    return ok ? 0 : INVALID;
}

int RILC_RegisterUnsolicitedHandler(void *handle, Indication callback)
{
    pthread_mutex_lock(&mutex);
    int ok = valid(handle);
    if (ok) local.callback = callback; // NULL unregisters. No unsolicited traffic.
    pthread_mutex_unlock(&mutex);
    if (ok) fputs("ril_local_callback\n", stderr);
    return ok ? 0 : INVALID;
}

static int unavailable(void *handle)
{
    pthread_mutex_lock(&mutex);
    int ok = valid(handle);
    pthread_mutex_unlock(&mutex);
    return ok ? UNAVAILABLE : INVALID;
}

int RILC_Reconnect(void *handle)
{
    fputs("ril_reconnect_unavailable\n", stderr);
    return unavailable(handle);
}

int RILC_SetIndicationFilter(void *handle, int *filter, size_t count)
{
    (void)filter;
    (void)count;
    fputs("ril_filter_unavailable\n", stderr);
    return unavailable(handle);
}

int RILC_Send(void *handle, uint32_t id, void *data, size_t length,
              Response reply, uint32_t channel)
{
    // CP2A RILC_Send rejects synchronously at 0xb138 when there is no
    // transport. No request is queued and no response callback is owed.
    (void)id;
    (void)channel;
    (void)reply;
    fputs("ril_send_unavailable\n", stderr);
    if (!data && length) return INVALID;
    return unavailable(handle);
}
