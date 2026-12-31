// The private binderfs context has no HDI service manager. Exchange the
// installed allocator stubs directly, preserving proxy death notifications.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <cstdio>
#include <dlfcn.h>
#include "v1_4/allocator_proxy.h"
#include "v1_4/allocator_stub.h"

namespace OHOS::HDI::Display::Buffer {
using Object = sptr<IRemoteObject>;
static Object peer;
bool installPeer(const Object &allocator)
{
    if (!allocator || !allocator->IsProxyObject() || peer) return false;
    peer = allocator;
    return true;
}
void *allocatorLibrary()
{
    static void *lib = dlopen("/vendor/lib64/liballocator_service_1.4.z.so", RTLD_NOW | RTLD_LOCAL);
    return lib;
}
Object localStub()
{
    using Interface = V1_4::IAllocator;
    auto lib = allocatorLibrary();
    if (!lib) { puts(dlerror()); return nullptr; }
    auto factory = reinterpret_cast<Interface *(*)()>(dlsym(lib, "AllocatorImplGetInstance"));
    sptr<Interface> service = factory ? factory() : nullptr;
    if (!service || service->IsProxy()) return nullptr;
    return new V1_4::AllocatorStub(service);
}
namespace V1_4 {
sptr<IAllocator> IAllocator::Get(bool)
{
    if (!peer) return nullptr;
    puts("camera_allocator=remote");
    return new AllocatorProxy(peer);
}
}
namespace V1_0 {
sptr<IAllocator> IAllocator::Get(bool stub)
{
    return V1_4::IAllocator::Get(stub);
}
}
}
