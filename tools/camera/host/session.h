#pragma once
#include "../bridge/channel.h"
#include <sys/wait.h>
#include <sys/prctl.h>
#include <limits.h>
#include "stream.h"

struct DeviceEvents final : ICameraDeviceVdiCallback {
    int32_t OnError(VdiErrorType, int32_t) override { ++events; return 0; }
    int32_t OnResult(uint64_t, const std::vector<uint8_t> &) override { ++events; return 0; }
};

#include "synthetic.h"

static pid_t startWorker(bool synthetic, unsigned frames)
{
    int pair[2];
    char binary[PATH_MAX];
    if ((!synthetic && !realpath("../hwl", binary)) || socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair) ||
        fcntl(panther::socketFd, F_GETFD) != -1 || errno != EBADF) return -1;
    pid_t parent = getpid();
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent ||
            dup2(pair[1], panther::socketFd) < 0) _exit(101);
        close(pair[0]);
        close(pair[1]);
        if (synthetic) _exit(syntheticWorker(frames));
        char env[] = "LD_LIBRARY_PATH=/vendor/panther";
        char *vars[] = {env, nullptr};
        execle("/vendor/panther/linker64", "/vendor/panther/linker64", binary, "--janeiro", nullptr, vars);
        _exit(102);
    }
    if (dup2(pair[0], panther::socketFd) < 0) return -1;
    close(pair[0]);
    close(pair[1]);
    return pid;
}

static int exercise(ICameraHostVdi *host, const std::string &id, bool stream, unsigned frames, bool synthetic, bool repeat)
{
    OHOS::sptr<ICameraDeviceVdi> device, second;
    OHOS::sptr<ICameraDeviceVdiCallback> cb = new DeviceEvents();
    if (host->OpenCamera(id, nullptr, second) != -3 || second ||
        host->OpenCamera("unknown", cb, second) != -3 || second) return 40;
    int rc = host->OpenCamera(id, cb, device);
    printf("bridge open=%s rc=%d valid=%d\n", id.c_str(), rc, device != nullptr);
    if (rc || !device) return 41;
    int busy = host->OpenCamera(id, cb, second);
    OHOS::sptr<IStreamOperatorVdi> op;
    if (stream && (rc = preview(host, id, device.GetRefPtr(), op, frames, synthetic, repeat))) return rc;
    int closed = device->Close();
    if (stream) {
        std::vector<VdiStreamAttribute> stale;
        if (op->GetStreamAttributes(stale) != Preview::CAMERA_CLOSED) return 58;
    }
    int again = device->Close();
    printf("bridge close=%s rc=%d duplicate=%d again=%d\n", id.c_str(), closed, busy, again);
    return busy == -1 && !second && closed == 0 && again == -5 ? 0 : 42;
}
