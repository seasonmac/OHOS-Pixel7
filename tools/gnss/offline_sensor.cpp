// GPS-only, in-process service for the pinned CP2A Android GPS daemon.
// CP2A platform libraries use std::__1, not the app NDK's std::__ndk1.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __1
#include <android/binder_interface_utils.h>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <vector>

namespace aidl::android::hardware::common { class Ashmem; }
namespace aidl::android::hardware::sensors {
enum class SensorType : int32_t;
class SensorInfo;
}

namespace aidl::android::frameworks::sensorservice {
using hardware::common::Ashmem;
using hardware::sensors::SensorInfo;
using hardware::sensors::SensorType;
using ndk::ScopedAStatus;
using ndk::SpAIBinder;
using std::shared_ptr;
class IDirectReportChannel;

class IEventQueue;
class IEventQueueCallback;

// Declaration order verified against V1's ISensorManagerDefault vtable.
// Use the actual generated base constructor, binder class and fromBinder.
class ISensorManager : public ndk::ICInterface {
public:
    static shared_ptr<ISensorManager> fromBinder(const SpAIBinder &);
#ifndef HAS_BINDER_SHELL_COMMAND
    // Platform ICInterface has a shell method absent in the application NDK.
    virtual binder_status_t handleShellCommand(int, int, int, const char **, uint32_t) {
        return STATUS_UNKNOWN_TRANSACTION;
    }
#endif
    virtual ScopedAStatus createAshmemDirectChannel(const Ashmem &, int64_t,
                                                    shared_ptr<IDirectReportChannel> *) = 0;
    virtual ScopedAStatus createEventQueue(const shared_ptr<IEventQueueCallback> &,
                                          shared_ptr<IEventQueue> *) = 0;
    virtual ScopedAStatus createGrallocDirectChannel(const ndk::ScopedFileDescriptor &, int64_t,
                                                     shared_ptr<IDirectReportChannel> *) = 0;
    virtual ScopedAStatus getDefaultSensor(SensorType, SensorInfo *) = 0;
    virtual ScopedAStatus getSensorList(std::vector<SensorInfo> *) = 0;
    virtual ScopedAStatus getInterfaceVersion(int32_t *) = 0;
    virtual ScopedAStatus getInterfaceHash(std::string *) = 0;
};

class BnSensorManager : public ndk::BnCInterface<ISensorManager> {
public:
    BnSensorManager();
    ~BnSensorManager() override;
    ScopedAStatus getInterfaceVersion(int32_t *) override;
    ScopedAStatus getInterfaceHash(std::string *) override;
    SpAIBinder createBinder() override;
};
static_assert(sizeof(BnSensorManager) == 80);
static_assert(sizeof(std::vector<SensorInfo>) == 24);
static_assert(sizeof(ScopedAStatus) == 8);

// android.frameworks.sensorservice V1 ISensorManager.aidl
static constexpr int32_t RESULT_NOT_EXIST = 1;
static constexpr int32_t RESULT_BAD_VALUE = 5;

class IEventQueue : public ndk::ICInterface {
public:
    static shared_ptr<IEventQueue> fromBinder(const SpAIBinder &);
#ifndef HAS_BINDER_SHELL_COMMAND
    virtual binder_status_t handleShellCommand(int, int, int, const char **, uint32_t) {
        return STATUS_UNKNOWN_TRANSACTION;
    }
#endif
    virtual ScopedAStatus disableSensor(int32_t) = 0;
    virtual ScopedAStatus enableSensor(int32_t, int32_t, int64_t) = 0;
    virtual ScopedAStatus getInterfaceVersion(int32_t *) = 0;
    virtual ScopedAStatus getInterfaceHash(std::string *) = 0;
};

class BnEventQueue : public ndk::BnCInterface<IEventQueue> {
public:
    BnEventQueue();
    ~BnEventQueue() override;
    ScopedAStatus getInterfaceVersion(int32_t *) override;
    ScopedAStatus getInterfaceHash(std::string *) override;
    SpAIBinder createBinder() override;
};
static_assert(sizeof(BnEventQueue) == 80);

// Retain the caller's callback for the lifetime of this queue. With no
// sensors, no handle can be enabled and no events can ever be sent.
class OfflineQueue final : public BnEventQueue {
    const shared_ptr<IEventQueueCallback> callback;
public:
    explicit OfflineQueue(const shared_ptr<IEventQueueCallback> &cb) : callback(cb) {}
    ScopedAStatus disableSensor(int32_t) override {
        fprintf(stderr, "sensor_disable_invalid_handle\n");
        return ScopedAStatus::fromServiceSpecificError(RESULT_BAD_VALUE);
    }
    ScopedAStatus enableSensor(int32_t, int32_t, int64_t) override {
        fprintf(stderr, "sensor_enable_invalid_handle\n");
        return ScopedAStatus::fromServiceSpecificError(RESULT_BAD_VALUE);
    }
};

class Offline final : public BnSensorManager {
    static ScopedAStatus unsupported() {
        return ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }
public:
    ScopedAStatus createAshmemDirectChannel(const Ashmem &, int64_t,
                                            shared_ptr<IDirectReportChannel> *) override {
        return unsupported();
    }
    ScopedAStatus createEventQueue(const shared_ptr<IEventQueueCallback> &cb,
                                  shared_ptr<IEventQueue> *out) override {
        if (!cb || !out) return ScopedAStatus::fromServiceSpecificError(RESULT_BAD_VALUE);
        auto queue = ndk::SharedRefBase::make<OfflineQueue>(cb);
        auto binder = queue->asBinder();
        if (!binder.get()) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_STATE);
        auto back = IEventQueue::fromBinder(binder);
        int32_t version = 0;
        if (back.get() != queue.get() || back->isRemote() ||
            !back->getInterfaceVersion(&version).isOk() || version != 1) {
            fprintf(stderr, "sensor_queue_abi_failed\n");
            return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_STATE);
        }
        *out = queue;
        fprintf(stderr, "sensor_queue_v1_local\n");
        return ScopedAStatus::ok();
    }
    ScopedAStatus createGrallocDirectChannel(const ndk::ScopedFileDescriptor &, int64_t,
                                             shared_ptr<IDirectReportChannel> *) override {
        return unsupported();
    }
    ScopedAStatus getDefaultSensor(SensorType, SensorInfo *) override {
        fprintf(stderr, "sensor_default_unavailable\n");
        return ScopedAStatus::fromServiceSpecificError(RESULT_NOT_EXIST);
    }
    ScopedAStatus getSensorList(std::vector<SensorInfo> *out) override {
        // CP2A supplies an empty vector. Never clear foreign SensorInfo objects.
        if (!out || !out->empty()) return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_ARGUMENT);
        fprintf(stderr, "sensor_list_empty\n");
        return ScopedAStatus::ok();
    }
};

static AIBinder *localSensorService() {
    static auto instance = ndk::SharedRefBase::make<Offline>();
    auto binder = instance->asBinder();
    if (!binder.get()) return nullptr;
    auto back = ISensorManager::fromBinder(binder);
    int32_t version = 0;
    if (back.get() != instance.get() || back->isRemote() ||
        !back->getInterfaceVersion(&version).isOk() || version != 1) {
        fprintf(stderr, "sensor_abi_failed\n");
        return nullptr;
    }
    fprintf(stderr, "sensor_abi_v1_local\n");
    AIBinder_incStrong(binder.get());
    return binder.get();
}
}

extern "C" AIBinder *AServiceManager_waitForService(const char *name) {
    if (name && !strcmp(name, "android.frameworks.sensorservice.ISensorManager/default"))
        return aidl::android::frameworks::sensorservice::localSensorService();
    using Wait = AIBinder *(*)(const char *);
    auto next = reinterpret_cast<Wait>(dlsym(RTLD_NEXT, "AServiceManager_waitForService"));
    return next ? next(name) : nullptr;
}
