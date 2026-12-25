// OHOS arm64 only. Query the real location service loader in a disposable process.
// Never call enable/start, query cached fixes, write to GPIO or change the location switch.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

#define SERVICE "/vendor/lib64/libgnss_interface_service_2.0.z.so"
#define VENDOR "vendorGnssAdapter.so"
#define CLASS "4OHOS3HDI8Location23LocationVendorInterface"
typedef struct {
    size_t size;
    void (*slots[11])(void);
} Table;
typedef struct {
    size_t size;
    const Table *(*get)(void);
} Device;
_Static_assert(sizeof(Table) == 96 && sizeof(Device) == 16, "GNSS v2 arm64 layout");
static const char *names[] = {
    "enableGnss", "disableGnss", "startGnss", "stopGnss", "injectsGnssReferenceInfo",
    "setGnssConfigPara", "removeAuxiliaryData", "injectExtendedEphemeris",
    "getCachedLocationsSize", "flushCachedGnssLocations", "getGnssModuleIface"
};

static int inspect(const Table *table)
{
    if (!table) return 10;
    printf("table_size=%zu\n", table->size);
    if (table->size != sizeof(*table)) return 11;
    int missing = 0;
    for (size_t i = 0; i < sizeof(names)/sizeof(*names); ++i) {
        if (!table->slots[i]) {
            printf("missing=%s\n", names[i]);
            missing++;
        }
    }
    return missing ? 12 : 0;
}

int main(void)
{
    setbuf(stdout, NULL);
    alarm(8);
    void *service = dlopen(SERVICE, RTLD_NOW | RTLD_LOCAL);
    if (!service) {
        printf("service_error=%s\n", dlerror());
        return 2;
    }
    void *(*instance)(void) = dlsym(service, "_ZN" CLASS "11GetInstanceEv");
    const Table *(*resolve)(const void *) = dlsym(service, "_ZNK" CLASS "22GetGnssVendorInterfaceEv");
    void (*destroy)(void) = dlsym(service, "_ZN" CLASS "15DestroyInstanceEv");
    if (!instance || !resolve || !destroy) return 3;
    void *self = instance();
    if (!self) return 4;
    const Table *table = resolve(self);
    printf("service_table=%s\n", table ? "present" : "null");
    int rc = inspect(table);
    void *vendor = dlopen(VENDOR, RTLD_LAZY | RTLD_LOCAL);
    if (!vendor) {
        printf("vendor_error=%s\n", dlerror());
        rc = table ? 13 : 10;
    } else {
        const Device *dev = dlsym(vendor, "GnssVendorInterface");
        if (!dev) rc = 14;
        else {
            printf("device_size=%zu getter=%d\n", dev->size, dev->get != NULL);
            if (dev->size != sizeof(*dev) || !dev->get) rc = 15;
        }
        dlclose(vendor);
    }
    destroy();
    dlclose(service);
    printf("probe_rc=%d\n", rc);
    return rc;
}
