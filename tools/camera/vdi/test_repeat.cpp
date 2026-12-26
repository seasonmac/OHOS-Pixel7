// Compile the production capture methods on the host with a local queue and
// scripted worker, without touching camera hardware or allocating image data.
#include "repeat.h"
#include <cassert>
#include <future>
#include <vector>

namespace {
using panther::Preview;
using panther::Result;
constexpr int UNKNOWN_ERROR = 0, NO_ERROR = 0, METHOD_NOT_SUPPORTED = -4, INVALID_ARGUMENT = -3, DEVICE_ERROR = -6, BUFFER_LOST = 1;
int Status(Result r)
{
    if (r == Result::Ok) return NO_ERROR;
    if (r == Result::Denied) return -7;
    if (r == Result::Closed) return -5;
    if (r == Result::Unsupported) return METHOD_NOT_SUPPORTED;
    return r == Result::Busy ? -1 : INVALID_ARGUMENT;
}
// Test objects live until Shutdown joins the worker.
template<class T> struct sptr {
    T *ptr = nullptr;
    sptr() = default;
    sptr(T *p) : ptr(p) {}
    T *operator->() const { return ptr; }
    explicit operator bool() const { return ptr != nullptr; }
};
struct BufferProducerSequenceable {};
struct VdiCaptureInfo {
    std::vector<int32_t> streamIds_{1};
    std::vector<uint8_t> captureSetting_;
    bool enableShutterCallback_ = true;
};
using Event = std::vector<std::pair<int32_t, int32_t>>;
struct IStreamOperatorVdiCallback {
    unsigned started = 0, shots = 0;
    std::function<void(int)> shutter;
    std::function<void(int, int)> ended;
    std::promise<int> done;
    int OnCaptureStarted(int, const std::vector<int32_t> &) { ++started; return 0; }
    int OnFrameShutter(int id, const std::vector<int32_t> &, uint64_t stamp)
    {
        ++shots;
        assert(stamp == shots);
        shutter(id);
        return 0;
    }
    int OnCaptureEnded(int id, const Event &events)
    {
        assert(events.size() == 1 && events[0].first == 1);
        ended(id, events[0].second);
        return 0;
    }
    int OnCaptureError(int, const Event &) { done.set_value(-1); return 0; }
};
struct Interface {
    virtual int AttachBufferQueue(int, const sptr<BufferProducerSequenceable> &) = 0;
    virtual int DetachBufferQueue(int) = 0;
    virtual int Capture(int, const VdiCaptureInfo &, bool) = 0;
    virtual int CancelCapture(int) = 0;
    virtual ~Interface() = default;
};
} // namespace

namespace panther {
constexpr unsigned previewLimit = 8;
static unsigned sequence, failAt;
template<class Consumer> bool requestPreview(unsigned, Consumer consumer)
{
    ++sequence;
    return sequence != failAt && consumer(nullptr, 0, sequence);
}
struct PreviewQueue {
    bool attached = false;
    bool Attached() const { return attached; }
    bool Attach(const sptr<BufferProducerSequenceable> &) { return attached = true; }
    void Detach() { attached = false; }
    bool Push(const uint8_t *, size_t, uint64_t, bool) { return attached; }
};
} // namespace panther

namespace {
panther::Repeater repeater;
panther::Session<bool, sptr<IStreamOperatorVdiCallback>> session(
    [](unsigned, unsigned) { return true; }, [](uint64_t token) { repeater.Closing(token); });
static bool DefaultPreviewSetting(unsigned, const std::vector<uint8_t> &settings)
{
    return settings.empty();
}
using panther::DeviceState;
using DeviceCallback = bool;
using VdiResultCallbackMode = int;
constexpr int PER_FRAME = 0, ON_CHANGED = 1, OHOS_SENSOR_INFO_TIMESTAMP = 17;
constexpr uint8_t OHOS_CAMERA_MUTE_MODE_OFF = 0, OHOS_CAMERA_MUTE_MODE_SOLID_COLOR_BLACK = 1;
bool MatchMute(const std::vector<uint8_t> &settings, uint8_t value)
{
    // A single byte stands in for the codec in this platform-independent test.
    return settings == std::vector<uint8_t>{value};
}
struct DeviceInterface {
    virtual int UpdateSettings(const std::vector<uint8_t> &) = 0;
    virtual int SetResultMode(int) = 0;
    virtual int GetEnabledResults(std::vector<int> &) = 0;
    virtual int EnableResult(const std::vector<int> &) = 0;
    virtual int DisableResult(const std::vector<int> &) = 0;
    virtual ~DeviceInterface() = default;
};
class Device final : public DeviceInterface {
public:
    uint64_t token_ = 0;
#include "device.inc"
};
std::function<void(uint64_t)> onTimestamp;
bool NotifyTimestamp(uint64_t token, uint64_t stamp)
{
    bool send = false;
    session.WithDevice(token, [&](DeviceState &state, bool) {
        send = state.ShouldNotify(stamp);
        return Result::Ok;
    });
    if (send) onTimestamp(stamp);
    return true;
}
class Stream final : public Interface {
public:
    uint64_t token_ = 0;
    bool nv21_ = true;
#include "capture.inc"
};

enum Scenario { Split, Full, Close, Failure, CameraKit };
void Run(Scenario scenario)
{
    Stream op;
    IStreamOperatorVdiCallback callback;
    BufferProducerSequenceable producer;
    VdiCaptureInfo info;
    info.enableShutterCallback_ = scenario != CameraKit;
    panther::sequence = 0;
    panther::failAt = scenario == Failure ? 1 : 0;
    assert(session.Open(1, true, op.token_) == Result::Ok);
    Device device;
    device.token_ = op.token_;
    std::vector<int> results{9};
    const std::vector<int> supported{OHOS_SENSOR_INFO_TIMESTAMP};
    assert(device.GetEnabledResults(results) == NO_ERROR && results.empty());
    assert(device.SetResultMode(2) == INVALID_ARGUMENT);
    assert(device.SetResultMode(PER_FRAME) == NO_ERROR);
    assert(device.SetResultMode(ON_CHANGED) == NO_ERROR);
    assert(device.EnableResult({}) == INVALID_ARGUMENT);
    assert(device.EnableResult({9}) == METHOD_NOT_SUPPORTED);
    assert(device.EnableResult(supported) == NO_ERROR);
    assert(device.DisableResult({9}) == METHOD_NOT_SUPPORTED);
    assert(device.GetEnabledResults(results) == NO_ERROR && results == supported);
    unsigned delivered = 0;
    onTimestamp = [&](uint64_t stamp) {
        assert(++delivered == stamp);
        assert(device.GetEnabledResults(results) == NO_ERROR && results == supported);
        if (scenario == Full && delivered == 3) assert(device.DisableResult(supported) == NO_ERROR);
    };
    assert(session.Bind(op.token_, &callback) == Result::Ok);
    assert(session.WithPreview(op.token_, [](Preview &p, unsigned camera) {
        assert(p.Create(1) == Result::Ok);
        return p.Commit(camera, [](unsigned, uint32_t &limit) { limit = 8; return true; });
    }) == Result::Ok);
    assert(op.Capture(11, info, true) == INVALID_ARGUMENT);
    assert(op.AttachBufferQueue(1, &producer) == 0);
    assert(device.UpdateSettings({}) == INVALID_ARGUMENT);
    assert(device.UpdateSettings({OHOS_CAMERA_MUTE_MODE_SOLID_COLOR_BLACK}) == METHOD_NOT_SUPPORTED);
    assert(device.UpdateSettings({5, 6}) == METHOD_NOT_SUPPORTED);
    assert(op.Capture(11, info, true) == -7 && panther::sequence == 0);
    assert(device.UpdateSettings({OHOS_CAMERA_MUTE_MODE_OFF}) == NO_ERROR);
    auto done = callback.done.get_future();
    callback.shutter = [&](int id) {
        assert(op.CancelCapture(55) == INVALID_ARGUMENT);
        assert(op.DetachBufferQueue(1) == -1);
        assert(op.Capture(23, info, true) == -1);
        if (scenario == Split && callback.shots == 3) {
            assert(op.CancelCapture(id) == 0);
            assert(op.CancelCapture(id) == INVALID_ARGUMENT);
        }
        if (scenario == Close) assert(session.Close(op.token_) == Result::Ok);
    };
    callback.ended = [&](int id, int count) {
        if (scenario == CameraKit) {
            assert(repeater.Cancel(op.token_ + 1, id) == Result::Invalid);
            assert(op.CancelCapture(id + 1) == INVALID_ARGUMENT);
            assert(op.CancelCapture(id) == NO_ERROR);
        }
        assert(op.CancelCapture(id) == INVALID_ARGUMENT);
        if (scenario == Split && id == 11) {
            assert(count == 3);
            assert(op.Capture(12, info, true) == NO_ERROR);
            return;
        }
        if (scenario != Close) {
            assert(op.Capture(13, info, true) == -1);
            assert(op.DetachBufferQueue(1) == 0);
        }
        callback.done.set_value(count);
    };
    assert(op.Capture(11, info, true) == NO_ERROR);
    assert(done.wait_for(std::chrono::seconds(2)) == std::future_status::ready);
    assert(done.get() == (scenario == Split ? 5 : (scenario == Full || scenario == CameraKit) ? 8 : scenario == Close ? 1 : -1));
    assert(repeater.Shutdown());
    assert(callback.shots == ((scenario == Failure || scenario == CameraKit) ? 0u : scenario == Close ? 1u : 8u));
    assert(callback.started == (scenario == Failure ? 0u : scenario == Split ? 2u : 1u));
    assert(delivered == ((scenario == Split || scenario == CameraKit) ? 8u : scenario == Full ? 3u : 0u));
    assert(session.CloseAll() == Result::Ok);
    assert(device.GetEnabledResults(results) == -5 && results.empty());
    assert(device.EnableResult(supported) == -5);
    assert(device.UpdateSettings({0}) == -5);
    onTimestamp = {};
}
} // namespace

int main()
{
    DeviceState state;
    assert(!state.ShouldNotify(5));
    state.timestamps = state.onChange = true;
    assert(state.ShouldNotify(5));
    assert(!state.ShouldNotify(5));
    assert(state.ShouldNotify(6));
    state.onChange = false;
    assert(state.ShouldNotify(6));
    state.blocked = true;
    assert(!state.ShouldNotify(7));
    for (unsigned i = 0; i < 20; ++i) {
        Run(Split);
        Run(Full);
        Run(CameraKit);
        Run(Close);
        Run(Failure);
    }
}
