// Tests include the patched registration and lifecycle methods verbatim.
// Replace only the platform IPC wrappers, callback storage and vendor API.
#include <atomic>
#include <cassert>
#include <memory>
#include <mutex>
#include <thread>
#include <unordered_map>
#include <vector>
#include "location_vendor_lib.h"

using OHOS::HDI::Location::GnssConfigParameter;
using OHOS::HDI::Location::GnssStartCategory;
using OHOS::HDI::Location::GnssBasicConfigPara;
enum { GNSS_WORKING_MODE_STANDALONE = 1 };
struct GnssCachingConfig { uint32_t interval; bool fifoFullNotify; };
struct GnssConfigPara {
    struct { uint32_t minInterval; int gnssMode; } gnssBasic;
    GnssCachingConfig gnssCaching;
};

#define HDF_LOGE(...) ((void)0)
#define HDF_LOGI(...) ((void)0)
enum { HDF_SUCCESS = 0, HDF_FAILURE = -1, HDF_ERR_INVALID_PARAM = -2 };
enum GnssStartType { GNSS_START_TYPE_NORMAL = 1 };
template<class T> struct sptr : std::shared_ptr<T> {
    using std::shared_ptr<T>::shared_ptr;
    sptr(std::nullptr_t = nullptr) {}
    T *GetRefPtr() const { return this->get(); }
};
template<class T> struct wptr {
    T *target;
    wptr(T *p = nullptr) : target(p) {}
    sptr<T> promote() const { return sptr<T>(target, [](T *) {}); }
};
struct IRemoteObject {
    struct DeathRecipient {
        virtual ~DeathRecipient() = default;
        virtual void OnRemoteDied(const wptr<IRemoteObject>&) = 0;
    };
    std::vector<std::shared_ptr<DeathRecipient>> listeners;
    bool proxy = true, fail = false, early = false;
    int removed = 0;
    bool IsProxyObject() const { return proxy; }
    bool AddDeathRecipient(std::shared_ptr<DeathRecipient> observer)
    {
        if (fail) return false;
        listeners.push_back(observer);
        if (early) observer->OnRemoteDied(this);
        return true;
    }
    bool RemoveDeathRecipient(std::shared_ptr<DeathRecipient>)
    {
        ++removed;
        return true; // Keep references to simulate queued notifications.
    }
};
struct IGnssCallback {
    sptr<IRemoteObject> remote{new IRemoteObject};
};
namespace OHOS::HDI {
template<class T> sptr<IRemoteObject> hdi_objcast(const sptr<T>& cb) { return cb->remote; }
}
using LocationCallBackMap = std::unordered_map<IRemoteObject*, sptr<IGnssCallback>>;
LocationCallBackMap g_locationCallBackMap;
struct GnssCallbackStruct {};
struct GnssNetInitiatedCallbacks { void (*reportNiNotification)(); };
struct GnssNetInitiatedInterface { void (*setCallback)(GnssNetInitiatedCallbacks*); };
enum GnssModuleIfaceCategory { GNSS_NET_INITIATED_MODULE_INTERFACE };
void NiNotifyCallback() {}
void GetGnssCallbackMethods(GnssCallbackStruct*) {}
struct GnssInterfaceImpl {
    ~GnssInterfaceImpl();
    int EnableGnss(const sptr<IGnssCallback>&);
    int DisableGnss();
    int SetGnssConfigPara(const GnssConfigPara&);
    bool IsGnssBasicConfigValid(int);
    int StartGnss(GnssStartType);
    int StopGnss(GnssStartType);
    void ResetGnss();
    void ResetIfCurrent(const IRemoteObject::DeathRecipient*);
    void DisableGnssMeasurement() { ++measurements; }
    int measurements = 0;
};
struct LocationVendorInterface {
    static LocationVendorInterface *GetInstance() { static LocationVendorInterface api; return &api; }
    LocationVendorInterface *GetGnssVendorInterface() { return this; }
    const void *GetModuleInterface(int) { return nullptr; }
    int stops = 0, disables = 0;
    bool failEnable = false, failStop = false;
    GnssInterfaceImpl *reenter = nullptr;
    int enableGnss(GnssCallbackStruct*) { return failEnable ? -1 : 0; }
    int stopGnss(int);
    GnssConfigParameter last {};
    int setGnssConfigPara(GnssConfigParameter *config)
    {
        last = *config;
        return config->startCategory == 1 && config->u.gnssBasicConfig.gnssMode == 1 ? 0 : -22;
    }
    int startGnss(int) { return 0; }
    int disableGnss() { ++disables; return 0; }
};
#include "patched.inc"

int LocationVendorInterface::stopGnss(int type)
{
    assert(type == GNSS_START_TYPE_NORMAL);
    ++stops;
    if (reenter) {
        // The worker may wait for a callback thread before returning.
        std::thread reader([&] {
            assert(SnapshotCallbacks().empty());
            assert(reenter->StartGnss(GNSS_START_TYPE_NORMAL) == HDF_FAILURE);
        });
        reader.join();
    }
    return failStop ? -1 : 0;
}

int main()
{
    GnssInterfaceImpl owner, unrelated;
    auto *api = LocationVendorInterface::GetInstance();
    sptr<IGnssCallback> a(new IGnssCallback), b(new IGnssCallback);
    assert(!owner.EnableGnss(a));
    GnssConfigPara normal {{2000, GNSS_WORKING_MODE_STANDALONE}, {}};
    assert(unrelated.SetGnssConfigPara(normal) == HDF_FAILURE);
    assert(!owner.SetGnssConfigPara(normal));
    assert(api->last.size == sizeof(api->last));
    assert(api->last.u.gnssBasicConfig.size == sizeof(GnssBasicConfigPara));
    assert(api->last.u.gnssBasicConfig.minInterval == 2000);
    assert(owner.SetGnssConfigPara({{}, {90000, true}}) == -22);
    assert(api->last.startCategory == 2 && api->last.u.gnssCacheConfig.interval == 90000);
    assert(owner.SetGnssConfigPara({{0, 2}, {}}) == -22);
    assert(!owner.SetGnssConfigPara({{0, GNSS_WORKING_MODE_STANDALONE}, {}}));
    assert(api->last.u.gnssBasicConfig.minInterval == 0);
    assert(!owner.StartGnss(GNSS_START_TYPE_NORMAL));
    auto old = a->remote->listeners.at(0);
    assert(!owner.StopGnss(GNSS_START_TYPE_NORMAL));
    assert(!owner.DisableGnss() && a->remote->removed == 1);
    assert(!owner.EnableGnss(b));
    assert(!owner.StartGnss(GNSS_START_TYPE_NORMAL));
    old->OnRemoteDied(a->remote.get());
    unrelated.ResetGnss();
    assert(unrelated.DisableGnss() != 0);
    assert(api->stops == 1 && api->disables == 1);
    assert(SnapshotCallbacks().count(b->remote.get()) == 1);

    // Simulate re-registering the same remote after ordinary stop.
    assert(!owner.StopGnss(GNSS_START_TYPE_NORMAL));
    auto stale = b->remote->listeners.at(0);
    assert(!owner.EnableGnss(b) && b->remote->removed == 1);
    stale->OnRemoteDied(b->remote.get());
    assert(api->stops == 2 && api->disables == 1);
    assert(!owner.StartGnss(GNSS_START_TYPE_NORMAL));

    a->remote->fail = true;
    assert(owner.EnableGnss(a) != 0);
    a->remote->fail = false;
    a->remote->early = true;
    assert(owner.EnableGnss(a) != 0);
    a->remote->early = false;
    api->failEnable = true;
    assert(owner.EnableGnss(a) != 0 && a->remote->removed == 2);
    api->failEnable = false;
    assert(SnapshotCallbacks().count(b->remote.get()) == 1);

    auto active = b->remote->listeners.at(1);
    api->failStop = true;
    api->reenter = &owner;
    active->OnRemoteDied(nullptr);
    active->OnRemoteDied(nullptr);
    assert(api->stops == 3 && api->disables == 2 && owner.measurements == 1);
    assert(!g_registration && SnapshotCallbacks().empty());
    api->failStop = false;
    api->reenter = nullptr;
    a->remote->proxy = false;
    a->remote->fail = true;
    assert(!owner.EnableGnss(a));
    assert(!owner.DisableGnss());
    assert(api->disables == 3);
}
