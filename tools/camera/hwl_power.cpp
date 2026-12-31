// Private CP2A diagnostic. OHOS does not implement Android or Pixel power
// hints. Report this through the real V1 Binder interfaces, including the
// extension that Lyric unconditionally dereferences during configuration.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __1
#include <android/binder_interface_utils.h>
#include <cstdio>
#include <dlfcn.h>
#include <unistd.h>

using ndk::ScopedAStatus;
using ndk::SpAIBinder;

template<class ModeType, class BoostType>
class HintInterface : public ndk::ICInterface {
public:
#ifndef HAS_BINDER_SHELL_COMMAND
    virtual binder_status_t handleShellCommand(int, int, int, const char **, uint32_t)
    {
        return STATUS_UNKNOWN_TRANSACTION;
    }
#endif
    virtual ScopedAStatus setMode(ModeType, bool) = 0;
    virtual ScopedAStatus isModeSupported(ModeType, bool *) = 0;
    virtual ScopedAStatus setBoost(BoostType, int32_t) = 0;
    virtual ScopedAStatus isBoostSupported(BoostType, bool *) = 0;
    virtual ScopedAStatus getInterfaceVersion(int32_t *) = 0;
    virtual ScopedAStatus getInterfaceHash(std::string *) = 0;
};

namespace aidl::android::hardware::power {
enum class Mode : int32_t;
enum class Boost : int32_t;
class IPower : public HintInterface<Mode, Boost> {};
class BnPower : public ndk::BnCInterface<IPower> {
public:
    BnPower();
    ~BnPower() override;
    ScopedAStatus getInterfaceVersion(int32_t *) override;
    ScopedAStatus getInterfaceHash(std::string *) override;
    SpAIBinder createBinder() override;
};
}
namespace aidl::google::hardware::power::extension::pixel {
class IPowerExt : public HintInterface<const std::string &, const std::string &> {
public:
    static std::shared_ptr<IPowerExt> fromBinder(const SpAIBinder &);
};
class BnPowerExt : public ndk::BnCInterface<IPowerExt> {
public:
    BnPowerExt();
    ~BnPowerExt() override;
    ScopedAStatus getInterfaceVersion(int32_t *) override;
    ScopedAStatus getInterfaceHash(std::string *) override;
    SpAIBinder createBinder() override;
};
}

template<class Base, class ModeType, class BoostType>
class NoHints final : public Base {
    static ScopedAStatus unsupported(bool *out)
    {
        if (!out) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_ARGUMENT);
        *out = false;
        return ScopedAStatus::ok();
    }
public:
    ScopedAStatus setMode(ModeType, bool) override
    {
        return ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }
    ScopedAStatus isModeSupported(ModeType, bool *out) override { return unsupported(out); }
    ScopedAStatus setBoost(BoostType, int32_t) override
    {
        return ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }
    ScopedAStatus isBoostSupported(BoostType, bool *out) override
    {
        std::fprintf(stderr, "hwl power boost supported=0\n");
        return unsupported(out);
    }
};

static SpAIBinder attach()
{
    using namespace aidl::android::hardware::power;
    using namespace aidl::google::hardware::power::extension::pixel;
    using Power = NoHints<BnPower, Mode, Boost>;
    using Pixel = NoHints<BnPowerExt, const std::string &, const std::string &>;
    static_assert(sizeof(Power) == 80 && sizeof(Pixel) == 80);
    auto power = ndk::SharedRefBase::make<Power>()->asBinder();
    auto ext = ndk::SharedRefBase::make<Pixel>()->asBinder();
    if (!power.get() || !ext.get() || AIBinder_setExtension(power.get(), ext.get()) != STATUS_OK) return {};
    std::fprintf(stderr, "hwl power local=1 hints=unsupported\n");
    return power;
}

// Platform sp<T> is a non-trivial one-word return on this image. Keep the
// process and context references until _exit. Never publish on host Binder.
struct Strong {
    void *object;
    ~Strong() {}
};

template<class T>
static T lookup(void *lib, const char *name)
{
    auto result = reinterpret_cast<T>(dlsym(lib, name));
    if (!result) {
        std::fprintf(stderr, "hwl power missing %s\n", name);
        _exit(48);
    }
    return result;
}

static bool verify(AIBinder *power, bool remote)
{
    using aidl::google::hardware::power::extension::pixel::IPowerExt;
    SpAIBinder extension;
    int status = AIBinder_getExtension(power, extension.getR());
    std::fprintf(stderr, "hwl power extension remote=%d rc=%d valid=%d\n", remote, status,
                 extension.get() != nullptr);
    if (status || !extension.get() || AIBinder_isRemote(extension.get()) != remote) return false;
    auto object = IPowerExt::fromBinder(extension);
    if (!object || object->isRemote() != remote) return false;
    bool supported = true;
    auto result = object->isBoostSupported("CAMERA_LAUNCH", &supported);
    auto death = AIBinder_DeathRecipient_new([](void *) { _exit(49); });
    int link = AIBinder_linkToDeath(extension.get(), death, nullptr);
    if (!link) AIBinder_unlinkToDeath(extension.get(), death, nullptr);
    AIBinder_DeathRecipient_delete(death);
    std::fprintf(stderr, "hwl power dispatch remote=%d ok=%d supported=%d death=%d\n",
                 remote, result.isOk(), supported, link);
    return result.isOk() && !supported && (!remote || !link);
}

static SpAIBinder proxy;
extern "C" void camera_power_init(int notify)
{
    void *binder = dlopen("libbinder.so", RTLD_NOW);
    void *ndk = dlopen("libbinder_ndk.so", RTLD_NOW);
    if (!binder || !ndk) _exit(50);
    auto process = lookup<Strong (*)()>(binder, "_ZN7android12ProcessState4selfEv")();
    if (!process.object) _exit(51);
    if (notify >= 0) {
        auto local = attach();
        if (!local.get() || !verify(local.get(), false)) _exit(52);
        auto context = lookup<Strong (*)(AIBinder *)>(ndk,
            "_Z25AIBinder_toPlatformBinderP8AIBinder")(local.get());
        auto thread = lookup<void *(*)()>(binder, "_ZN7android14IPCThreadState4selfEv")();
        if (!context.object || !thread) _exit(53);
        lookup<void (*)(void *, const Strong &)>(binder,
            "_ZN7android14IPCThreadState19setTheContextObjectERKNS_2spINS_7BBinderEEE")(thread, context);
        if (!lookup<bool (*)(void *)>(binder,
            "_ZN7android12ProcessState20becomeContextManagerEv")(process.object)) _exit(54);
        if (write(notify, "P", 1) != 1) _exit(55);
        close(notify);
        lookup<void (*)()>(ndk, "ABinderProcess_joinThreadPool")();
        _exit(56);
    }
    Strong none{};
    auto context = lookup<Strong (*)(void *, const Strong &)>(binder,
        "_ZN7android12ProcessState16getContextObjectERKNS_2spINS_7IBinderEEE")(process.object, none);
    if (!context.object) _exit(57);
    proxy.set(lookup<AIBinder *(*)(const Strong &)>(ndk,
        "_Z27AIBinder_fromPlatformBinderRKN7android2spINS_7IBinderEEE")(context));
    if (!proxy.get() || !AIBinder_isRemote(proxy.get()) || !verify(proxy.get(), true)) _exit(58);
}

extern "C" AIBinder *camera_power()
{
    if (proxy.get()) AIBinder_incStrong(proxy.get());
    return proxy.get();
}
