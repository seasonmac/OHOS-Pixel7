#pragma once
// The launcher binds a fresh binderfs node in a private mount namespace
// before either process loads libipc. Never register on the system context.
namespace OHOS::HDI::Display::Buffer {
void *allocatorLibrary();
sptr<IRemoteObject> localStub();
bool installPeer(const sptr<IRemoteObject> &);
}
namespace Alloc = OHOS::HDI::Display::Buffer;
constexpr uint32_t exchangeAllocator = 0x4300;
static bool privateServer;
static bool privateContext()
{
    struct stat a {}, b {};
    struct ucred peer {};
    socklen_t size = sizeof(peer);
    return !getsockopt(0, SOL_SOCKET, SO_PEERCRED, &peer, &size) && size == sizeof(peer) &&
        peer.uid == 0 && peer.pid == getppid() && !stat("/mnt/panther-camera", &a) &&
        !stat("/dev/binder", &b) && S_ISCHR(a.st_mode) && a.st_dev == b.st_dev &&
        a.st_rdev == b.st_rdev && a.st_ino == b.st_ino;
}

class CameraEndpoint final : public OHOS::IPCObjectStub {
public:
    explicit CameraEndpoint(HdfDeviceObject &host)
        : IPCObjectStub(Cam::ICameraHost::GetDescriptor(), true), host_(host) {}
    int OnRemoteRequest(uint32_t code, MessageParcel &data, MessageParcel &reply, OHOS::MessageOption &) override
    {
        auto uid = OHOS::IPCSkeleton::GetCallingUid();
        auto pid = OHOS::IPCSkeleton::GetCallingPid();
        if (uid != 1000 || pid <= 1 || pid == getpid()) return -1;
        if (code == exchangeAllocator) {
            if (!Alloc::installPeer(data.ReadRemoteObject())) return -1;
            auto allocator = Alloc::localStub();
            return allocator && reply.WriteRemoteObject(allocator) ? 0 : -1;
        }
        if (code > Cam::CMD_CAMERA_HOST_OPEN_CAMERA) return -1;
        printf("camera_call=%u uid=%d pid=%d\n", code, uid, pid);
        return dispatch(host_, code, data, reply) ? 0 : -1;
    }
private:
    HdfDeviceObject &host_;
};

static bool joinPool()
{
    pthread_t thread;
    if (pthread_create(&thread, nullptr, [](void *) -> void * {
        OHOS::IPCSkeleton::JoinWorkThread();
        return nullptr;
    }, nullptr) || pthread_detach(thread)) return false;
    return true;
}

static int serveCamera(HdfDeviceObject &host)
{
    if (!privateContext() || getuid() != 3028) return 122;
    Remote endpoint = new CameraEndpoint(host);
    if (!OHOS::IPCSkeleton::SetContextObject(endpoint)) return 123;
    if (!joinPool()) return 124;
    printf("camera_server=%d uid=%d\n", getpid(), getuid());
    char ack;
    if (send(0, "R", 1, MSG_NOSIGNAL) != 1 || recv(0, &ack, 1, MSG_TRUNC) != 1 || ack != 'A') {
        // A dead peer can still have stream callbacks in flight. Exit the
        // isolated process without unloading a DSO under a worker thread.
        _exit(125);
    }
    return 0;
}

static int cameraClient(bool real)
{
    if (!privateContext() || chdir("/") || setgroups(0, nullptr) || setgid(1000) || setuid(1000)) return 126;
    char ready;
    if (recv(0, &ready, 1, MSG_TRUNC) != 1 || ready != 'R') return 127;
    cameraProxy = OHOS::IPCSkeleton::GetContextObject();
    if (!cameraProxy || !cameraProxy->IsProxyObject()) return 128;
    if (!joinPool()) return 131;
    printf("camera_client=%d uid=%d\n", getpid(), getuid());
    MessageParcel data, reply;
    auto allocator = Alloc::localStub();
    if (!allocator || !data.WriteRemoteObject(allocator) ||
        !sendCommand(cameraProxy, exchangeAllocator, data, reply) ||
        !Alloc::installPeer(reply.ReadRemoteObject())) return 132;
    HdfDeviceObject remote {};
    int rc = initializeHost(remote) ? enumerate(remote, true, panther::previewLimit, real) : 129;
    if (!rc && send(0, "A", 1, MSG_NOSIGNAL) != 1) rc = 130;
    cameraProxy = nullptr;
    return rc;
}
