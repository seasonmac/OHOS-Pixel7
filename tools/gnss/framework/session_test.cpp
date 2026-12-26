// Run the staged framework methods against a status-only HDI. No radio,
// satellite samples, simulated fixes or timers.
#include <atomic>
#include <cassert>
#include <cstdint>
#include <functional>
#include <initializer_list>
#include <string>
#include <mutex>
#define HDF_DRIVERS_INTERFACE_AGNSS_ENABLE
#define HDF_DRIVERS_INTERFACE_GEOFENCE_ENABLE
namespace ffrt { using mutex = std::mutex; }
namespace OHOS::Location {
enum {
    GNSS_WORKING_STATUS_NONE, GNSS_WORKING_STATUS_SESSION_BEGIN,
    GNSS_WORKING_STATUS_SESSION_END, GNSS_WORKING_STATUS_ENGINE_ON,
    GNSS_WORKING_STATUS_ENGINE_OFF
};
static std::string board = "panther";
namespace system {
std::string GetParameter(std::string name, std::string) {
    assert(name == "ohos.boot.hardware");
    return board;
}
}
#define LBSLOGD(...) ((void)0)
#define LBSLOGI(...) ((void)0)
#define LBSLOGE(...) ((void)0)
enum { GNSS_BATCHING_WORKING_STATUS_NONE, GNSS_BATCHING_WORKING_STATUS_ENGINE_ON = 3 };
enum class ServiceRunningState { STATE_RUNNING, STATE_NOT_START };
enum { ENABLED = 1, GNSS_START_TYPE_NORMAL = 1, START_GNSS, STOP_GNSS, HDI_EVENT };
using LocationErrCode = int;
const int ERRCODE_SUCCESS = 0;
enum class LocationProcessStage { ENABLE_GNSS_PROCESS, GNSS_REQUEST_RECORD_PROCESS, START_GNSS_PROCESS, STOP_GNSS_PROCESS };
namespace HookUtils {
int ExecuteHook(LocationProcessStage, void*, void*) { return 0; }
}
void WriteLocationInnerEvent(int, std::initializer_list<std::string>) {}
void WriteGnssStateEvent(std::string, int, int) {}
namespace CommonUtils { int GetCurrentTimeStamp() { return 0; } }
namespace PermissionManager { bool CheckLocationSwitchIgnoredPermission(int, int) { return false; } }
namespace LocationDataRdbManager { int QuerySystemSwitchState() { return ENABLED; } }
struct LocationConfigManager {
    static LocationConfigManager *GetInstance() { static LocationConfigManager cfg; return &cfg; }
    bool allowed = true;
    bool GetGnssEnableState() { return allowed; }
};
struct WorkRecord {
    int GetTokenId(int) { return 0; }
    int GetFirstTokenId(int) { return 0; }
    int GetUid(int) { return 0; }
    int GetPid(int) { return 0; }
    std::string GetName(int) { return {}; }
};
struct LocatorRequestStruct { std::string bundleName; };
template<typename T> using sptr = T*;
struct IGnssInterface {
    int enables = 0, enableRc = 0;
    int EnableGnss(int *callback) { assert(callback); ++enables; return enableRc; }
    int starts = 0, stops = 0, startRc = 0, stopRc = 0;
    std::function<void()> synchronous;
    static IGnssInterface *Get() { static IGnssInterface hdi; return &hdi; }
    int StartGnss(int) { ++starts; if (synchronous) synchronous(); return startRc; }
    int StopGnss(int) { ++stops; return stopRc; }
};
constexpr auto GNSS_SERVICE_NAME = "gnss_interface_service";
constexpr auto AGNSS_SERVICE_NAME = "agnss_interface_service";
constexpr auto GEOFENCE_SERVICE_NAME = "geofence_interface_service";
struct GnssAbility {
    std::atomic<int> gnssWorkingStatus_ {GNSS_WORKING_STATUS_NONE};
    std::atomic<int> gnssBatchingWorkingStatus_ {GNSS_BATCHING_WORKING_STATUS_NONE};
    int *gnssCallback_ = nullptr;
    ffrt::mutex hdiMutex_;
    int attaches = 0, extensions = 0, unloads = 0;
    bool available = true, callbackAvailable = true, extras = false;
    bool registerToAbility_ = true;
    ServiceRunningState state_ = ServiceRunningState::STATE_RUNNING;
    int requests = 1;
    int GetRequestNum() { return requests; }
    bool CheckIfHdiConnected();
    bool ConnectHdi();
    void OnStop();
    bool IsDeviceLoaded(const std::string &name) { return name == GNSS_SERVICE_NAME ? available : extras; }
    bool ConnectGnssHdi() {
        if (!available) return false;
        ++attaches;
        if (callbackAvailable) gnssCallback_ = &attaches;
        return true;
    }
    bool ConnectAgnssHdi() { ++extensions; return extras; }
    bool ConnectGeofenceHdi() { ++extensions; return extras; }
    bool RemoveHdi() { ++unloads; return true; }
    void SetAgnssServer() {}
    bool IsGnssBatchingEnabled() { return gnssBatchingWorkingStatus_.load() == 3; }
    bool IsSupportGps() { return true; }
    bool EnableGnss();
    void DisableGnss() {}
    void SetPositionMode() {}
    bool IsGnssEnabled();
    void StartGnss();
    void StopGnss();
    void RequestRecord(WorkRecord&, bool);
    void ReportGnssSessionStatus(int);
};
#include "staged.inc"
}
int main()
{
    using namespace OHOS::Location;
    WorkRecord request;
    GnssAbility ability;
    auto &state = ability.gnssWorkingStatus_;
    auto *api = IGnssInterface::Get();
    ability.available = false;
    ability.RequestRecord(request, true);
    assert(!api->starts && !api->enables && !ability.CheckIfHdiConnected());
    ability.available = true;
    ability.callbackAvailable = false;
    ability.RequestRecord(request, true);
    assert(!api->starts && !api->enables && !ability.CheckIfHdiConnected());
    ability.callbackAvailable = true;
    api->enableRc = -1;
    ability.RequestRecord(request, true);
    assert(!api->starts && api->enables == 1 && state == GNSS_WORKING_STATUS_NONE);
    api->enableRc = 0;
    ability.RequestRecord(request, true);
    assert(api->starts == 1 && state == GNSS_WORKING_STATUS_SESSION_BEGIN);
    assert(ability.CheckIfHdiConnected() && ability.extensions == 0);
    assert(api->enables == 2 && ability.attaches == 2);
    ability.ReportGnssSessionStatus(2);
    ability.StartGnss();
    assert(api->starts == 1 && state == GNSS_WORKING_STATUS_SESSION_BEGIN);
    ability.ReportGnssSessionStatus(4);
    ability.ReportGnssSessionStatus(4);
    ability.StartGnss();
    assert(state == PANTHER_STOP_PENDING && api->starts == 1 && api->stops == 0);
    LocationConfigManager::GetInstance()->allowed = false;
    ability.RequestRecord(request, true);
    assert(api->starts == 1 && api->stops == 0);
    LocationConfigManager::GetInstance()->allowed = true;
    api->stopRc = -1;
    ability.RequestRecord(request, true);
    assert(state == PANTHER_STOP_PENDING && api->starts == 1 && api->stops == 1);
    api->stopRc = 0;
    ability.RequestRecord(request, true);
    assert(state == GNSS_WORKING_STATUS_SESSION_BEGIN && api->starts == 2 && api->stops == 2);
    ability.ReportGnssSessionStatus(4);
    ability.requests = 0;
    ability.RequestRecord(request, false);
    assert(state == GNSS_WORKING_STATUS_SESSION_END && api->stops == 3 && api->starts == 2);
    ability.requests = 1;
    api->startRc = -1;
    ability.RequestRecord(request, true);
    assert(state == GNSS_WORKING_STATUS_SESSION_END && api->starts == 3);
    api->startRc = 0;
    api->synchronous = [&]{ ability.ReportGnssSessionStatus(4); };
    ability.RequestRecord(request, true);
    assert(state == PANTHER_STOP_PENDING && api->starts == 4);
    api->synchronous = [&]{ state = GNSS_WORKING_STATUS_ENGINE_OFF; };
    ability.RequestRecord(request, true);
    ability.ReportGnssSessionStatus(4);
    assert(state == GNSS_WORKING_STATUS_ENGINE_OFF && api->starts == 5);
    assert(ability.extensions == 0 && ability.attaches == 2);
    ability.OnStop();
    assert(!ability.unloads);
    board = "other";
    assert(!ability.CheckIfHdiConnected());
    assert(!ability.ConnectHdi() && ability.extensions == 1);
    ability.extras = true;
    assert(ability.ConnectHdi() && ability.extensions == 3);
    ability.OnStop();
    assert(ability.unloads == 1);
    state = GNSS_WORKING_STATUS_ENGINE_ON;
    api->synchronous = {};
    ability.RequestRecord(request, true);
    ability.ReportGnssSessionStatus(2);
    ability.ReportGnssSessionStatus(4);
    ability.StartGnss();
    assert(state == GNSS_WORKING_STATUS_SESSION_BEGIN && api->starts == 6 && api->stops == 4);

    // Reader gone and no ENGINE_OFF. The last unsubscribe sees -EIO,
    // and only an explicit new subscription may try to drain and restart.
    api->stopRc = -5;
    ability.requests = 0;
    ability.RequestRecord(request, false);
    assert(api->stops == 5 && state == GNSS_WORKING_STATUS_SESSION_BEGIN); // other board
    board = "panther";
    ability.RequestRecord(request, false);
    assert(api->stops == 6 && api->starts == 6);
    ability.requests = 1;
    LocationConfigManager::GetInstance()->allowed = false;
    ability.RequestRecord(request, true);
    assert(api->stops == 6 && api->starts == 6);
    LocationConfigManager::GetInstance()->allowed = true;
    ability.RequestRecord(request, true);
#if TEST_STOP_RECOVERY
    assert(state == PANTHER_STOP_PENDING && api->starts == 6 && api->stops == 7);
    api->stopRc = 0;
    ability.RequestRecord(request, true);
    assert(state == GNSS_WORKING_STATUS_SESSION_BEGIN && api->starts == 7 && api->stops == 8);
    ability.RequestRecord(request, true);
    assert(api->starts == 7 && api->stops == 8);
    // A stop racing a late StartGnss reply must retain pending cleanup.
    state = GNSS_WORKING_STATUS_SESSION_END;
    api->stopRc = -5;
    api->synchronous = [&] { ability.StopGnss(); };
    ability.StartGnss();
    assert(state == PANTHER_STOP_PENDING && api->starts == 8 && api->stops == 9);
#else
    api->stopRc = 0;
    ability.RequestRecord(request, true);
    assert(state == GNSS_WORKING_STATUS_SESSION_BEGIN && api->starts == 6 && api->stops == 6);
#endif
}
