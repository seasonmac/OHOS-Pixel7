// CP2A libgooglecamerahal.so GetCameraIdList at 0x30fc4 calls HWL
// vtable byte offset 40 with a std::vector<unsigned int>* argument.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <new>
#include <vector>
#ifdef HWL_METADATA
#include "hwl_metadata.h"
#endif

extern "C" int enumerate_hwl(void *provider, void *expected_base)
{
    using List = std::vector<unsigned int>;
    static_assert(sizeof(List) == 24 && sizeof(unsigned int) == 4);
    using GetIds = int (*)(const void *, List *);
    void **table;
    std::memcpy(&table, provider, sizeof(table));
    Dl_info info{};
    if (!table || !dladdr(table, &info) || info.dli_fbase != expected_base ||
        !dladdr(table[5], &info) || info.dli_fbase != expected_base) return 18;
    auto get_ids = reinterpret_cast<GetIds>(table[5]);
    // Process exits immediately. Do not free vendor storage via the NDK allocator.
    alignas(List) unsigned char storage[sizeof(List)];
    List *ids = new (storage) List;
    int status = get_ids(provider, ids);
    std::fprintf(stderr, "hwl ids rc=%d count=%zu\n", status, ids->size());
    if (status || ids->empty() || ids->size() > 32 || ids->size() > ids->capacity()) return 19;
    for (size_t i = 0; i < ids->size(); ++i) {
        unsigned id = (*ids)[i];
        for (size_t j = 0; j < i; ++j) if ((*ids)[j] == id) return 20;
        std::fprintf(stderr, "hwl id index=%zu value=%u\n", i, id);
    }
#ifdef HWL_METADATA
    return inspect_hwl_devices(provider, *ids);
#else
    return 0;
#endif
}
