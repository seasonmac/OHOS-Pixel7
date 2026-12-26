// Run the staged framework methods against a status-only HDI. No radio,
// satellite samples, simulated fixes or timers.
#include <atomic>
#include <cassert>
#include <cstdint>
#include <functional>
#include <initializer_list>
#include <string>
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
enum { ENABLED = 1, GNSS_START_TYPE_NORMAL = 1, START_GNSS, STOP_GNSS, HDI_EVENT };
using LocationErrCode = int;
const int ERRCODE_SUCCESS = 0;
enum class LocationProcessStage { GNSS_REQUEST_RECORD_PROCESS, START_GNSS_PROCESS, STOP_GNSS_PROCESS };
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
    int starts = 0, stops = 0, startRc = 0, stopRc = 0;
    std::function<void()> synchronous;
    static IGnssInterface *Get() { static IGnssInterface hdi; return &hdi; }
    int StartGnss(int) { ++starts; if (synchronous) synchronous(); return startRc; }
    int StopGnss(int) { ++stops; return stopRc; }
};
struct GnssAbility {
    std::atomic<int> gnssWorkingStatus_ {GNSS_WORKING_STATUS_ENGINE_ON};
    int requests = 1;
    int GetRequestNum() { return requests; }
    bool CheckIfHdiConnected() { return true; }
    bool ConnectHdi() { return true; }
    bool IsSupportGps() { return true; }
    void EnableGnss() {}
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
    ability.RequestRecord(request, true);
    assert(api->starts == 1 && state == GNSS_WORKING_STATUS_SESSION_BEGIN);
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
    board = "other";
    state = GNSS_WORKING_STATUS_ENGINE_ON;
    api->synchronous = {};
    ability.RequestRecord(request, true);
    ability.ReportGnssSessionStatus(2);
    ability.ReportGnssSessionStatus(4);
    ability.StartGnss();
    assert(state == GNSS_WORKING_STATUS_SESSION_BEGIN && api->starts == 6 && api->stops == 4);
}
