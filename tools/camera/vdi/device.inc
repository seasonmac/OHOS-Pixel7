// Included inside Device only in builds with verified preview delivery.
    int32_t UpdateSettings(const std::vector<uint8_t> &settings) override
    {
        return Status(session.WithDevice(token_, [&](DeviceState &state, const DeviceCallback &) {
            if (settings.empty()) return Result::Invalid;
            if (MatchMute(settings, OHOS_CAMERA_MUTE_MODE_OFF)) {
                state.blocked = false;
                return Result::Ok;
            }
            if (MatchMute(settings, OHOS_CAMERA_MUTE_MODE_SOLID_COLOR_BLACK)) {
                // The bridge cannot synthesize muted frames. Stop the active
                // sequence and block further requests instead of leaking live video.
                state.blocked = true;
                repeater.Closing(token_);
            }
            return Result::Unsupported;
        }));
    }

    int32_t SetResultMode(VdiResultCallbackMode mode) override
    {
        return Status(session.WithDevice(token_, [&](DeviceState &state, const DeviceCallback &) {
            if (mode != PER_FRAME && mode != ON_CHANGED) return Result::Invalid;
            state.onChange = mode == ON_CHANGED;
            return Result::Ok;
        }));
    }

    int32_t GetEnabledResults(std::vector<int32_t> &results) override
    {
        results.clear();
        return Status(session.WithDevice(token_, [&](DeviceState &state, const DeviceCallback &) {
            if (state.timestamps) results.push_back(OHOS_SENSOR_INFO_TIMESTAMP);
            return Result::Ok;
        }));
    }

    int32_t EnableResult(const std::vector<int32_t> &results) override { return Subscribe(results, true); }
    int32_t DisableResult(const std::vector<int32_t> &results) override { return Subscribe(results, false); }

private:
    int32_t Subscribe(const std::vector<int32_t> &results, bool enabled)
    {
        return Status(session.WithDevice(token_, [&](DeviceState &state, const DeviceCallback &) {
            if (results.empty()) return Result::Invalid;
            if (results.size() != 1 || results[0] != OHOS_SENSOR_INFO_TIMESTAMP) return Result::Unsupported;
            state.timestamps = enabled;
            if (!enabled) state.last = 0;
            return Result::Ok;
        }));
    }
