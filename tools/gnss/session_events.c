// Location sessions only. Never forward a vendor log message, tag, or format
// argument. Reduce known events to fixed tokens before any output or storage.
#include <string.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <android/log.h>
#endif

static void classify(const char *line)
{
    if (!line) return;
#define MARK(s, name) if (strstr(line, s)) { (void)write(2, name "\n", sizeof(name)); return; }
    MARK("Fail to parse patch /efs/sec_efs/sensorhub_urgent_fw.patch", "rx_optional_patch_missing")
    MARK("Fail to parse patch", "rx_patch_parse_error")
    MARK("Patch loaded and verified (02/02 - 100%)", "rx_patch_verified")
    MARK("OnFirmwareDownloadDone() bOk=1", "rx_download_done")
    MARK("OnFirmwareDownloadDone() bOk=0", "rx_download_error")
    MARK("OnLhReady", "rx_ready")
    MARK("ESW:READY", "rx_esw_ready")
    MARK("OnChipReset", "OnChipReset")
    MARK("OnBeforeRequestStart: load_properties error", "rx_property_load_error")
    MARK("Failed to read config file [/vendor/etc/gnss/gps.conf]", "rx_missing_gps_conf")
    MARK("Failed to read config file", "rx_config_read_error")
    MARK("Failed to parse config file", "rx_config_parse_error")
    MARK("GlEngineImplStd::LoadComponents: Starting with ME on-", "rx_me_loading")
    MARK("GlEngineImplStd::LoadComponents: Finished loading components", "rx_engine_loaded")
    MARK("GlEngineImplStd::SetPpsPlatformTime", "rx_pps_time")
    MARK("Set Radio Performance failed", "rx_radio_config_error")
    MARK("OnChipPvt request Started", "rx_chip_pvt_start")
    MARK("GpsInterfaceStateRunningRequest", "rx_request_running")
    MARK("GLL CB: GlReqOnStart(", "rx_gll_start")
    MARK("GLL CB: GlReqOnStop(", "rx_gll_stop")
    MARK("GLL CB: GlReqOnResponse(", "rx_gll_response")
    MARK("GLL CB: GlReqOnMeas", "rx_gll_meas")
    MARK("GlMeSrdAcqMgrSm::", "rx_acquisition_manager")
    MARK("GlMeSrdSatTrackMgr::", "rx_tracking_manager")
    MARK("Bbd::BbdPacket::OnRead", "rx_bbd_read")
    MARK("GPS_START", "GPS_START")
    MARK("GPS_STOP", "GPS_STOP")
    MARK("GPS_CLEANUP", "GPS_CLEANUP")
    MARK("startSvStatus", "startSvStatus")
    MARK("stopSvStatus", "stopSvStatus")
    MARK("BrcmGpsLhdHal::OnIpcConnect", "rx_lhd_ipc")
    MARK("Unable to start", "rx_start_error")
#undef MARK
}

#ifdef __ANDROID__
static void sanitized(const struct __android_log_message *m)
{
    if (m) classify(m->message);
}
__attribute__((constructor)) static void setup(void)
{
    __android_log_set_logger(sanitized);
    __android_log_set_minimum_priority(ANDROID_LOG_VERBOSE);
    (void)write(2, "rx_filter_ready\n", sizeof("rx_filter_ready"));
}
#endif
