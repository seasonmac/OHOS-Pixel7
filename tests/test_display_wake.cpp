// Compile the actual service method with deterministic substitutes for RS and listeners.
#include <cassert>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#define TLOGI(...)
#define TLOGE(...)
#define TLOGW(...)
enum class DisplayState { UNKNOWN, OFF, ON };
enum class ScreenPowerState { POWER_ON, POWER_OFF, INVALID_STATE, POWER_SUSPEND };
enum class DisplayPowerEvent { DISPLAY_ON, DISPLAY_OFF };
enum class EventStatus { BEGIN };
constexpr int DISPLAY_ID_INVALID = -1;
std::string product = "panther";
namespace OHOS::system {
std::string GetParameter(const std::string &key, const char *) {
    assert(key == "ohos.boot.hardware");
    return product;
}
}
struct DisplayPowerController {
    DisplayState displayState_ = DisplayState::UNKNOWN;
    std::recursive_mutex mutex_;
    bool SetDisplayState(DisplayState);
} controller;
struct DisplayManagerService {
    static DisplayManagerService &GetInstance() { static DisplayManagerService s; return s; }
    ScreenPowerState power = ScreenPowerState::POWER_ON;
    bool turnOff = false;
    int queries = 0;
    ScreenPowerState GetScreenPower(int id) {
        assert(id == 0);
        ++queries;
        std::thread t([&] {
            // A pending OFF must be free to run during the synchronous RS query.
            assert(controller.mutex_.try_lock());
            controller.mutex_.unlock();
            if (turnOff) assert(controller.SetDisplayState(DisplayState::OFF));
        });
        t.join();
        return power;
    }
};
struct DisplayManagerAgentController {
    static DisplayManagerAgentController &GetInstance() { static DisplayManagerAgentController c; return c; }
    std::vector<int> trace;
    void NotifyDisplayPowerEvent(DisplayPowerEvent event, EventStatus status) {
        assert(status == EventStatus::BEGIN);
        trace.push_back(event == DisplayPowerEvent::DISPLAY_ON ? 1 : -1);
    }
    void NotifyDisplayStateChanged(int id, DisplayState state) {
        assert(id == DISPLAY_ID_INVALID);
        trace.push_back(state == DisplayState::ON ? 2 : -2);
    }
};
#include "method.inc"
int main() {
    auto &rs = DisplayManagerService::GetInstance();
    auto &trace = DisplayManagerAgentController::GetInstance().trace;
    auto on = [] { return controller.SetDisplayState(DisplayState::ON); };
    auto off = [] { return controller.SetDisplayState(DisplayState::OFF); };
    assert(on() && off() && !off() && on());
    assert((trace == std::vector<int>{1, 2, -1, -2, 1, 2}) && !rs.queries);
    trace.clear();
    product = "other";
    rs.power = ScreenPowerState::POWER_OFF;
    assert(!on() && !rs.queries);
    product = "panther";
    for (auto power : {ScreenPowerState::POWER_ON, ScreenPowerState::INVALID_STATE,
                       ScreenPowerState::POWER_SUSPEND}) {
        rs.power = power;
        assert(!on());
    }
    assert(trace.empty());
    rs.power = ScreenPowerState::POWER_OFF;
#ifdef PATCHED
    assert(on() && rs.queries == 4);
    assert((trace == std::vector<int>{1, 2}));
    trace.clear();
    rs.turnOff = true;
    assert(!on() && controller.displayState_ == DisplayState::OFF);
    assert((trace == std::vector<int>{-1, -2}));
#else
    assert(!on() && !rs.queries && trace.empty());
#endif
}
