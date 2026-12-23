#ifndef SA30_QWEN_H
#define SA30_QWEN_H

#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* A session runs synchronously on its own worker. Both callbacks must be nonblocking.
 * Input: 16 kHz mono PCM S16LE. Return an even byte count (at most capacity),
 * 0 for pending, -1 for EOS, -2 to cancel. Output: 24 kHz mono PCM S16LE.
 * Consume or copy before returning. Return nonzero to cancel stale output.
 */
typedef int (*Sa30QwenRead)(void *opaque, unsigned char *data, int capacity);
typedef int (*Sa30QwenWrite)(void *opaque, const unsigned char *data, int bytes);
typedef void (*Sa30TempoReport)(void *opaque, int64_t source_ms, int64_t raw_ms,
                                int64_t adjusted_ms, int final);
typedef struct {
    int64_t input_bytes;
    int64_t output_bytes;
    int64_t first_packet_ms; /* -1 until the first accepted audio delta */
    int http_status;
    int tls_verified;
} Sa30QwenStats;

enum Sa30QwenResult {
    SA30_OK = 0, SA30_CONFIG = 2, SA30_NETWORK = 3, SA30_TLS = 4,
    SA30_UPGRADE = 5, SA30_PROTOCOL = 6, SA30_SERVICE = 7,
    SA30_PCM = 8, SA30_CANCEL = 9, SA30_TIMEOUT = 10, SA30_NO_AUDIO = 11
};
int sa30_qwen_run(const char *path, Sa30QwenRead source, Sa30QwenWrite sink,
                  void *opaque, Sa30QwenStats *stats);
int sa30_qwen_check_tls(void);
int sa30_qwen_run_paced(const char *config_path, Sa30QwenRead source, Sa30QwenWrite sink,
                        void *opaque, Sa30QwenStats *stats, Sa30TempoReport report);

#ifdef __cplusplus
}
#endif
#endif
