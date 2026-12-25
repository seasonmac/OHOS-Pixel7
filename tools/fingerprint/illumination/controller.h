#pragma once
#include <v2_0/fingerprint_auth_types.h>

namespace panther::spot {
// For a dedicated, single-threaded process after exec only. The root
// supervisor creates an anonymous AF_UNIX SOCK_SEQPACKET pair before fork.
// Packets are HDI v2.0 SaCommand records, never a user-supplied node path.
// The supervisor must separately own and remove any UI layer.
enum class Ack : int32_t { Prepared = 1, FramesObserved = 2, Closed = 3 };
int serve(int socket);
}
