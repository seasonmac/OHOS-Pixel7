// Bionic-only diagnostic for an isolated lhd run without Android logd.
// Keep stderr private. Do not use this in location sessions.
#include <android/log.h>
#include <unistd.h>

__attribute__((constructor))
static void enable_process_log(void)
{
    __android_log_set_logger(__android_log_stderr_logger);
    __android_log_set_minimum_priority(ANDROID_LOG_VERBOSE);
    __android_log_write(ANDROID_LOG_INFO, "gnss-diag", "lhd_stderr=ready");
}
