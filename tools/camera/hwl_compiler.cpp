// Local CP2A AIDL endpoint. Use the stock TFLite compiler and its actual
// output descriptor. Failed compilation and cache misses remain failures.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __1
#include <android/binder_interface_utils.h>
#include <cstdio>
#include <mutex>
#include <vector>

extern "C" int GetConverterOpFilterVersion();
extern "C" int CompileTfliteFlatbuffer2(int, int64_t, const uint8_t *, size_t,
                                       uid_t, int *, int64_t *, char **);
extern "C" void LibEdgetpuTfliteCompilerFree(void *);

namespace aidl::com::google::edgetpu {
using ndk::ScopedAStatus;
using ndk::ScopedFileDescriptor;
using ndk::SpAIBinder;
using Options = std::vector<uint8_t>;

struct CompilerServiceOutput {
    ScopedFileDescriptor fd;
    int64_t size;
};
static_assert(sizeof(CompilerServiceOutput) == 16);

// Order from the V2 IEdgeTpuVendorServiceDefault vtable.
class IEdgeTpuVendorService : public ndk::ICInterface {
public:
#ifndef HAS_BINDER_SHELL_COMMAND
    virtual binder_status_t handleShellCommand(int, int, int, const char **, uint32_t)
    {
        return STATUS_UNKNOWN_TRANSACTION;
    }
#endif
    virtual ScopedAStatus compileTfLiteSubgraph(const ScopedFileDescriptor &, int64_t,
                                               const Options &, CompilerServiceOutput *) = 0;
    virtual ScopedAStatus getConverterOpFilterVersion(int32_t *) = 0;
    virtual ScopedAStatus tryReadCompileCache(const Options &, CompilerServiceOutput *) = 0;
    virtual ScopedAStatus getInterfaceVersion(int32_t *) = 0;
    virtual ScopedAStatus getInterfaceHash(std::string *) = 0;
};
class BnEdgeTpuVendorService : public ndk::BnCInterface<IEdgeTpuVendorService> {
public:
    BnEdgeTpuVendorService();
    ~BnEdgeTpuVendorService() override;
    ScopedAStatus getInterfaceVersion(int32_t *) override;
    ScopedAStatus getInterfaceHash(std::string *) override;
    SpAIBinder createBinder() override;
};
static_assert(sizeof(BnEdgeTpuVendorService) == 80);

class Compiler final : public BnEdgeTpuVendorService {
    std::mutex mutex;
    ScopedAStatus run(int input, int64_t size, const Options &opts, CompilerServiceOutput *out)
    {
        if (!out) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_ARGUMENT);
        std::lock_guard<std::mutex> guard(mutex);
        int fd = -1;
        int64_t length = 0;
        char *message = nullptr;
        // CP2A vendor service 0x4850..4870, 0x496c..4974, 0x49b0..49b4.
        int rc = CompileTfliteFlatbuffer2(input, size, opts.data(), opts.size(),
                                         AIBinder_getCallingUid(), &fd, &length, &message);
        std::fprintf(stderr, "hwl compiler cache_only=%d rc=%d output=%d\n",
                     input == -1, rc, fd >= 0 && length > 0);
        auto status = rc ? ScopedAStatus::fromServiceSpecificErrorWithMessage(rc, message ? message : "")
                         : ScopedAStatus::ok();
        LibEdgetpuTfliteCompilerFree(message);
        if (rc) return status;
        ScopedFileDescriptor result(fd);
        if (fd < 0 || length <= 0) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_STATE);
        out->fd = std::move(result);
        out->size = length;
        return status;
    }
public:
    ScopedAStatus compileTfLiteSubgraph(const ScopedFileDescriptor &fd, int64_t size,
                                       const Options &opts, CompilerServiceOutput *out) override
    {
        if (fd.get() < 0 || size <= 0) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_ARGUMENT);
        return run(fd.get(), size, opts, out);
    }
    ScopedAStatus tryReadCompileCache(const Options &opts, CompilerServiceOutput *out) override
    {
        return run(-1, 0, opts, out);
    }
    ScopedAStatus getConverterOpFilterVersion(int32_t *out) override
    {
        if (!out) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_ARGUMENT);
        *out = GetConverterOpFilterVersion();
        std::fprintf(stderr, "hwl compiler version=%d\n", *out);
        return ScopedAStatus::ok();
    }
};

extern "C" AIBinder *camera_compiler()
{
    static auto service = ndk::SharedRefBase::make<Compiler>()->asBinder();
    if (service.get()) AIBinder_incStrong(service.get());
    return service.get();
}
}
