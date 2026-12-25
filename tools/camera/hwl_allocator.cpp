// This plugin lives only in the probe's private chroot. CP2A's own allocator
// implements all AIDL methods. No context manager or global registration.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __1
#include <android/binder_interface_utils.h>
#include <cstdio>

// allocator-V2-service (d062cfe9...), 0x218c..0x21a0: malloc(80), C1.
// GrallocAllocator derives from BnAllocator, with ICInterface at offset 0.
extern "C" void construct(void *) asm("_ZN5pixel9allocator16GrallocAllocatorC1Ev");
static ndk::SpAIBinder start()
{
    static_assert(sizeof(ndk::SharedRefBase) == 32);
    void *storage = std::malloc(80);
    if (!storage) return {};
    construct(storage);
    auto object = static_cast<ndk::ICInterface *>(storage)->ref<ndk::ICInterface>();
    auto binder = object->asBinder();
    if (!binder.get() || AIBinder_isRemote(binder.get())) return {};
    std::fprintf(stderr, "hwl allocator pixel local=1\n");
    return binder;
}

extern "C" AIBinder *camera_allocator(bool acquire)
{
    static auto binder = start();
    if (binder.get() && acquire) AIBinder_incStrong(binder.get());
    return binder.get();
}
