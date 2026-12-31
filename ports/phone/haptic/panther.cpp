#include "ivibrator_interface_vdi.h"
#include <fcntl.h>
#include <linux/input.h>
#include <mutex>
#include <sys/ioctl.h>
#include <unistd.h>
#include <cstdio>
#include <cstring>

namespace OHOS::HDI::Vibrator::V1_1 {
class VibratorInterfaceImpl final : public IVibratorInterfaceVdi {
    std::mutex lock_;
    int fd_ = -1;
    int effect_ = -1;
    bool Open()
    {
        if (fd_ >= 0) return true;
        for (int i = 0; i < 32; ++i) {
            char path[64], name[128] = {};
            snprintf(path, sizeof(path), "/dev/input/event%d", i);
            int fd = open(path, O_RDWR | O_CLOEXEC);
            if (fd < 0) continue;
            if (ioctl(fd, EVIOCGNAME(sizeof(name)), name) > 0 && !strcmp(name, "cs40l26_input")) {
                fd_ = fd;
                return true;
            }
            close(fd);
        }
        return false;
    }
    bool Play(int value)
    {
        input_event ev = {};
        ev.type = EV_FF;
        ev.code = effect_;
        ev.value = value;
        return write(fd_, &ev, sizeof(ev)) == sizeof(ev);
    }
    bool Clear()
    {
        if (effect_ < 0) return true;
        bool stopped = Play(0);
        bool erased = ioctl(fd_, EVIOCRMFF, effect_) == 0;
        effect_ = -1;
        if (!erased || !stopped) {
            close(fd_);
            fd_ = -1;
            return false;
        }
        return true;
    }
public:
    ~VibratorInterfaceImpl() override
    {
        Clear();
        if (fd_ >= 0) close(fd_);
    }
    int32_t Init() override
    {
        std::lock_guard<std::mutex> guard(lock_);
        return Open() ? HDF_SUCCESS : HDF_FAILURE;
    }
    int32_t GetVibratorInfo(std::vector<HdfVibratorInfoVdi> &list) override
    {
        if (Init() != HDF_SUCCESS) return HDF_FAILURE;
        HdfVibratorInfoVdi info = {};
        info.deviceId = -1;
        info.vibratorId = 1;
        info.isLocal = 1;
        list.push_back(info);
        return HDF_SUCCESS;
    }
    int32_t GetDeviceVibratorInfo(std::vector<HdfVibratorInfoVdi> &list) override
    {
        return GetVibratorInfo(list);
    }
    int32_t StartOnce(uint32_t duration) override
    {
        if (!duration || duration > UINT16_MAX) return HDF_ERR_INVALID_PARAM;
        std::lock_guard<std::mutex> guard(lock_);
        if (!Clear() || !Open()) return HDF_FAILURE;
        ff_effect pulse = {};
        pulse.type = FF_PERIODIC;
        pulse.id = -1;
        pulse.replay.length = duration;
        pulse.u.periodic.waveform = FF_SINE;
        pulse.u.periodic.period = 6;
        pulse.u.periodic.magnitude = 48;
        if (ioctl(fd_, EVIOCSFF, &pulse) < 0) return HDF_FAILURE;
        effect_ = pulse.id;
        if (Play(1)) return HDF_SUCCESS;
        Clear();
        return HDF_FAILURE;
    }
    int32_t Stop(HdfVibratorModeVdi) override
    {
        std::lock_guard<std::mutex> guard(lock_);
        return Clear() ? HDF_SUCCESS : HDF_FAILURE;
    }
    int32_t IsVibratorRunning(bool &active) override
    {
        int fd = open("/sys/bus/i2c/devices/8-0043/default/vibe_state", O_RDONLY | O_CLOEXEC);
        if (fd < 0) return HDF_FAILURE;
        char state = 0;
        auto bytes = read(fd, &state, 1);
        close(fd);
        if (bytes != 1 || state < '0' || state > '2') return HDF_FAILURE;
        active = state == '1';
        return HDF_SUCCESS;
    }
    int32_t GetHapticCapacity(HapticCapacityVdi &caps) override
    {
        caps = {};
        caps.vibratorId = 1;
        return HDF_SUCCESS;
    }
    int32_t Start(const std::string &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t StartByIntensity(const std::string &, uint16_t) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t EnableVibratorModulation(uint32_t, uint16_t, int16_t) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t EnableCompositeEffect(const HdfCompositeEffectVdi &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t PlayHapticPattern(const HapticPaketVdi &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t GetHapticStartUpTime(int32_t, int32_t &) override { return HDF_ERR_NOT_SUPPORT; }
    int32_t GetEffectInfo(const std::string &, HdfEffectInfoVdi &info) override
    {
        info = {};
        return HDF_SUCCESS;
    }
};
