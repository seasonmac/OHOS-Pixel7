// Keep the actual CP2A allocator local to this process.
static bool allocator_name(const char *name)
{
    return hwl_private_binder && name &&
        !strcmp(name, "android.hardware.graphics.allocator.IAllocator/default");
}

static AIBinder *pixel_allocator(bool acquire)
{
    void *lib = dlopen("/vendor/panther/hwl-allocator.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "hwl allocator load failed %s\n", dlerror());
        _exit(39);
    }
    AIBinder *(*local)(bool) = dlsym(lib, "camera_allocator");
    if (!local) _exit(40);
    AIBinder *object = local(acquire);
    if (!object) _exit(41);
    // The returned Binder keeps dispatching to this plugin until process exit.
    return object;
}

void *AServiceManager_openDeclaredPassthroughHal(const char *interface, const char *instance, int flags)
{
    if (!hwl_private_binder || !interface || !instance || strcmp(interface, "mapper") ||
        strcmp(instance, "pixel") || flags != RTLD_NOW) return NULL;
    void *lib = dlopen("/vendor/panther/mapper.pixel.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "hwl mapper load failed %s\n", dlerror());
        return NULL;
    }
    if (!dlsym(lib, "AIMapper_loadIMapper")) _exit(42);
    fprintf(stderr, "hwl mapper pixel loaded\n");
    return lib;
}
