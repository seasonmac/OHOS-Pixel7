#include "controller.h"
#include "panel.h"
#include "cp3a_geometry.h"
#include <poll.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/un.h>

namespace panther::spot {
namespace {
namespace fp = OHOS::HDI::FingerprintAuth::V2_0;
volatile sig_atomic_t cancelled;
void cancel(int) { cancelled = 1; }

bool privateChannel(int fd)
{
    sockaddr_un name{};
    socklen_t len = sizeof(name);
    if (geteuid() || getsockname(fd, reinterpret_cast<sockaddr *>(&name), &len) ||
        name.sun_family != AF_UNIX || len != sizeof(sa_family_t)) return false;
    int type = 0;
    len = sizeof(type);
    if (getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &len) || type != SOCK_SEQPACKET) return false;
    ucred peer{};
    len = sizeof(peer);
    return !getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &len) && len == sizeof(peer) &&
        !peer.uid && peer.pid > 1 && peer.pid == getppid();
}

bool ack(int fd, Ack result)
{
    return send(fd, &result, sizeof(result), MSG_DONTWAIT | MSG_NOSIGNAL) == sizeof(result);
}
int pending(int fd, int ms)
{
    pollfd f{fd, POLLIN, 0};
    int n = poll(&f, 1, ms);
    if (cancelled || n < 0 || (n && f.revents != POLLIN)) return -1;
    return n;
}
bool receive(int fd, fp::SaCommand &cmd)
{
    return recv(fd, &cmd, sizeof(cmd), MSG_DONTWAIT | MSG_TRUNC) == sizeof(cmd) && !cancelled;
}

struct Lease {
    int handle = -1;
    bool attempted = false;
    ~Lease()
    {
        if (attempted) clear();
        if (handle >= 0) close(handle);
    }
    bool acquire()
    {
        handle = open(ModePath, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
        return handle >= 0 && flock(handle, LOCK_EX | LOCK_NB) == 0;
    }
    bool start()
    {
        if (attempted || cancelled) return false;
        attempted = true; // interrupted writes may already have reached the panel
        return pwrite(handle, "1", 1, 0) == 1;
    }
    bool clear()
    {
        if (!attempted) return true;
        // First cancel requested_state even if effective_state still reads 0.
        // Keep the kernel timeout unmodified. Never report success solely on write length.
        bool closed = shutdownVerified(
            [&] { return pwrite(handle, "0", 1, 0) == 1; },
            [] {
                uint32_t mode;
                return !panel_read(ModePath, 0, &mode) && mode == Off;
            }, now, [] { usleep(10000); });
        attempted = false;
        return closed;
    }
};

bool run(int fd, Lease &lease, const Panel &panel)
{
    Snapshot base{};
    if (!panel.sample(base) || base.local != Off || !ack(fd, Ack::Prepared)) return false;
    const auto armed = now();
    if (armed < 0) return false;
    // Refuse a stalled CRTC before touching the hardware.
    for (;;) {
        Snapshot s{};
        auto request = pending(fd, 4);
        if (request < 0 || !panel.sample(s) || s.local != Off || s.sequence < base.sequence ||
            s.timestamp < base.timestamp || now() < armed || now() - armed >= 1000) return false;
        if (!request) continue;
        fp::SaCommand cmd{};
        if (!receive(fd, cmd)) return false;
        if (cmd.id == fp::DISABLE_SENSOR_ILLUMINATION || cmd.id == fp::TURN_OFF_SENSOR_ILLUMINATION)
            return true;
        if (cmd.id != fp::TURN_ON_SENSOR_ILLUMINATION) return false;
        base = s;
        for (int i = 0; s.sequence - base.sequence < PeakFrames || s.timestamp <= base.timestamp; ++i) {
            if (i >= 30 || pending(fd, 3) != 0 || !panel.sample(s) || s.local != Off ||
                s.sequence < base.sequence) return false;
        }
        break;
    }
    const auto start = now();
    if (start < armed || start - armed >= 1000 || pending(fd, 0) != 0 || !lease.start() ||
        !panel.sample(base) || base.local == Off) return false;
    bool live = false;
    auto lastFrame = now();
    if (lastFrame < start) return false;
    uint64_t previous = base.sequence;
    for (;;) {
        int request = pending(fd, 3);
        if (request < 0) return false;
        if (request) {
            fp::SaCommand cmd{};
            return receive(fd, cmd) && (cmd.id == fp::TURN_OFF_SENSOR_ILLUMINATION ||
                cmd.id == fp::DISABLE_SENSOR_ILLUMINATION);
        }
        Snapshot s{};
        if (!panel.sample(s) || s.sequence < previous) return false;
        const auto t = now();
        if (t < start || t - lastFrame >= 60) return false;
        if (s.sequence != previous) lastFrame = t;
        previous = s.sequence;
        if (base.local == Enabling && s.local == On) base = s;
        const auto step = evaluate(s, base, t-start, live);
        if (step == Step::Close) return false;
        if (step == Step::Ready && !live) {
            if (pending(fd, 0) != 0 || !ack(fd, Ack::FramesObserved)) return false;
            live = true;
        }
    }
}
}

int serve(int socket)
{
    if (!privateChannel(socket)) return 2;
    struct sigaction action{};
    action.sa_handler = cancel;
    sigemptyset(&action.sa_mask);
    const int signals[] = {SIGTERM, SIGINT, SIGHUP, SIGQUIT};
    for (int sig : signals) if (sigaction(sig, &action, nullptr)) return 3;
    if (prctl(PR_SET_PDEATHSIG, SIGTERM) || !privateChannel(socket)) return 4;
    fp::SaCommand cmd{};
    if (pending(socket, 1000) != 1 || !receive(socket, cmd) ||
        cmd.id != fp::ENABLE_SENSOR_ILLUMINATION) return 5;
    const auto &area = cmd.param.enableSensorIllumination;
    constexpr PixelArea target{CP3A_X, CP3A_Y, CP3A_RADIUS};
    if (!matchesPanelArea(area.centerX, area.centerY, area.radius, target)) return 6;
    Panel panel;
    Lease lease;
    if (!panel.connect() || !lease.acquire()) return 7;
    bool normal = run(socket, lease, panel);
    if (!lease.clear()) return 9;
    if (!normal || !ack(socket, Ack::Closed)) return 8;
    return 0;
}
}
