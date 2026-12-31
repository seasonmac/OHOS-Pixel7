// Load the installed, hash-checked UHDF module in a fresh process. Do not
// link the client proxy here: it also exports IFingerprintAuthInterface::Get.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <hdf_device_desc.h>

#define DRIVER "/vendor/lib64/libfingerprint_auth_driver.z.so"
#define STUB "/vendor/lib64/libfingerprint_auth_stub_2.0.z.so"
#define SERVICE "/vendor/lib64/libfingerprint_auth_interface_service_2.0.z.so"
#define GET "_ZN4OHOS3HDI15FingerprintAuth4V2_025IFingerprintAuthInterface3GetEb"

static int from_file(const void *address, const char *expected)
{
    Dl_info info = {0};
    struct stat a, b;
    return address && dladdr(address, &info) && info.dli_fname && !stat(info.dli_fname, &a) &&
        !stat(expected, &b) && a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}

static void *load(const char *path)
{
    void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!handle) fprintf(stderr, "load %s: %s\n", path, dlerror());
    return handle;
}

int main(int argc, char **argv)
{
    if (argc != 2 || strcmp(argv[1], "load") || getenv("LD_PRELOAD") || getenv("LD_LIBRARY_PATH")) return 2;
    void *driver = load(DRIVER);
    if (!driver) return 10;
    struct HdfDriverEntry **desc = dlsym(driver, "driverDesc");
    if (!from_file(desc, DRIVER) || !from_file(*desc, DRIVER)) return 11;
    const struct HdfDriverEntry *entry = *desc;
    if (entry->moduleVersion != 1 || !from_file(entry->moduleName, DRIVER) ||
        strcmp(entry->moduleName, "drivers_peripheral_fingerprint_auth") ||
        !from_file((void *)entry->Bind, DRIVER) || !from_file((void *)entry->Init, DRIVER) ||
        !from_file((void *)entry->Release, DRIVER)) return 12;
    puts("driver_loaded=1 module_version=1 lifecycle_exports=1");
    if (!from_file(dlsym(driver, GET), STUB)) return 13;
    puts("stub_resolved=1");
    // Resolve only. The image's factory would construct a sample executor.
    // Load it only after confirming the driver and the real server-side stub.
    void *service = load(SERVICE);
    if (!service) return 14;
    if (!from_file(dlsym(service, "FingerprintAuthInterfaceImplGetInstance"), SERVICE)) return 15;
    puts("factory_resolved=1 factory_called=0 bind_called=0");
    // Normal process teardown releases registered static stub constructors.
    puts("FP_DRIVER_LOAD_OK");
    return 0;
}
