#pragma once

// Only the control thread writes handle and period. Vendor callbacks read period.
template<class SensorChannel, class StopSampling>
int StopChannel(SensorChannel &channel, void *api, StopSampling stop)
{
    const auto previous = channel.period.exchange(0);
    const int rc = stop(api, channel.handle);
    if (rc != 0) {
        // SensorService keeps the channel enabled on a failed stop.
        channel.period.store(previous);
        return rc;
    }
    channel.handle = 0;
    return 0;
}
