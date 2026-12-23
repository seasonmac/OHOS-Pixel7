#pragma once
#include <cstdint>
namespace OHOS { class MessageParcel; }

struct VideoGate {
    uint64_t session = 0;
    uint64_t epoch = 0;
    uint64_t sid = 0;
    int32_t codecId = -1;
    int32_t pid = -1;
    bool enabled = false;
    bool paused = true;
    int64_t presentedUs = INT64_MIN;
    char mode = 'O';
    int64_t captureUs = INT64_MIN;
};

namespace VideoPool {
constexpr uint32_t QUERY = 0x30A0;
constexpr uint32_t OFFER = QUERY + 1;
constexpr uint32_t POLL = QUERY + 2;
constexpr uint32_t RETURN = QUERY + 3;
constexpr uint32_t CANCEL = QUERY + 4;
constexpr uint32_t VID_AU = QUERY + 5;
constexpr uint32_t DRAIN = QUERY + 6;
int Handle(uint32_t code, OHOS::MessageParcel &data, OHOS::MessageParcel &reply, const VideoGate &gate);
int64_t FirstPts();
void Reset(uint64_t session, uint64_t epoch);
}
