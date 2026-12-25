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
    // CP2A gpsd 0x5a7a70 selects the literal "chip" or "host". This
    // describes the requested measurement engine, not proof it is running.
    if (strstr(line, "GlEngineImplStd::LoadComponents: Starting with ME on-")) {
        (void)write(2, "rx_me_loading\n", sizeof("rx_me_loading"));
        MARK("Starting with ME on-chip", "rx_me_chip")
        MARK("Starting with ME on-host", "rx_me_host")
        return;
    }
    MARK("GlReqSm::restart: ME switch from on-", "rx_me_switch")
    MARK("GlReqSm::Error: Substates of ON", "rx_me_request_error")
    MARK("GlReqSm::ProcessNewRequest(", "rx_me_request")
    MARK("GlMeSrdCtrlSm::EswPatchLoaded!", "rx_me_patch_loaded")
    MARK("GlDineCtrl::TurnAsicOn()", "rx_asic_on_request")
    MARK("GlDineCtrl::AsicToStandby()", "rx_asic_standby_request")
    MARK("GlDineCtrl::SetRfType(", "rx_rf_type_request")
    MARK("GlDineCtrl::SetRfMode(", "rx_rf_mode_request")
    MARK("GlDineCtrl::SetLnaMask(", "rx_lna_request")
    MARK("GlDineCtrl::SetRefClockParams(", "rx_clock_request")
    MARK("GlDineCtrl::SetMeasConfig(", "rx_me_config_request")
    MARK("SetClockAdjustEnable failed configuration", "rx_clock_config_error")
    MARK("SetSrchMode failed configuration", "rx_search_config_error")
    MARK("SetMtrkMode failed configuration", "rx_track_config_error")
    MARK("Cannot start onChipPvt request", "rx_chip_pvt_error")
    MARK("SetPinMuxPpsOut --ignored", "rx_pps_mux_ignored")
    MARK("SetPinMuxPpsOut", "rx_pps_mux_request")
    MARK("LH:PPSOUT on MUX", "rx_pps_mux")
    MARK("found PPS source", "rx_pps_source")
    MARK("Error fetching the pps device", "rx_pps_open_error")
    MARK("error parsing PPS info", "rx_pps_parse_error")
    MARK("Error stale PPS time", "rx_pps_stale")
    MARK("No PPS received so PPS-relative", "rx_pps_missing")
    MARK("gll_sysevt_rpc_frequency_captured:there is no reference cnt in clk detected", "rx_clock_missing")
    MARK("gll_sysevt_rpc_frequency_captured:TCXO offset from CNTIN is too big", "rx_clock_offset_error")
    MARK("gll_sysevt_rpc_frequency_captured:Tcxo Offset from Freq capture", "rx_clock_capture")
    MARK("Oscillator offset out of range", "rx_oscillator_rejected")
    // These messages can appear at high frequency. The session consumes
    // unique tokens only. Do not forward signal strength or per-SV fields.
    MARK("gll_sysevt_rpc_heartbeat(", "rx_me_heartbeat")
    MARK("gll_sysevt_rpc_radio_report(", "rx_radio_report")
    MARK("GlMeSrdSatRptRpcListener::gll_satrpt_rpc_noise(", "rx_noise_report")
    MARK("AGC report:: GPS:", "rx_agc_report")
    MARK("gll_satrpt_rpc_trk_msmt:satId=", "rx_tracking_report")
    MARK("gll_satrpt_rpc_sub_trk_msmt:satId=", "rx_sub_tracking_report")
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
