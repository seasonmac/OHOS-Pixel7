// Use the installed UHDF driver's Dispatch with the untouched parcels
// received from the generated client. No registration with global HDF.
class DriverEndpoint final : public OHOS::IPCObjectStub {
public:
    explicit DriverEndpoint(HdfDeviceObject &device)
        : IPCObjectStub(fp::IFingerprintAuthInterface::GetDescriptor(), true), device_(device) {}
    int OnRemoteRequest(uint32_t code, MessageParcel &data, MessageParcel &reply, OHOS::MessageOption &) override
    {
        if (code != fp::CMD_FINGERPRINT_AUTH_INTERFACE_GET_VERSION &&
            code != fp::CMD_FINGERPRINT_AUTH_INTERFACE_GET_EXECUTOR_LIST) return HDF_ERR_NOT_SUPPORT;
        pid_t uid = OHOS::IPCSkeleton::GetCallingUid();
        pid_t pid = OHOS::IPCSkeleton::GetCallingPid();
        std::printf("fp_driver_call=%u sender_uid=%d sender_pid=%d\n", code, uid, pid);
        if (uid != 1000 || pid <= 1 || pid == getpid()) return HDF_FAILURE;
        HdfDeviceIoClient client{};
        client.device = &device_;
        auto *in = ParcelToSbuf(&data);
        auto *out = ParcelToSbuf(&reply);
        int rc = in && out ? device_.service->Dispatch(&client, code, in, out) : HDF_FAILURE;
        if (in) HdfSbufRecycle(in);
        if (out) HdfSbufRecycle(out);
        return rc;
    }
private:
    HdfDeviceObject &device_;
};

static int request(HdfDeviceObject &device, Stage stage)
{
    if (!private_binder() || getuid() != 1115 || !device.service ||
        !device.service->Dispatch || stage() != 2) return 71;
    Object root = new DriverEndpoint(device);
    if (!OHOS::IPCSkeleton::SetContextObject(root)) return 72;
    pthread_t thread;
    if (pthread_create(&thread, nullptr, [](void *) -> void * {
        OHOS::IPCSkeleton::JoinWorkThread();
        return nullptr;
    }, nullptr) || pthread_detach(thread)) return 73;
    std::printf("fp_server_pid=%d uid=%d\n", getpid(), getuid());
    char ack = 0;
    if (send(0, "R", 1, MSG_NOSIGNAL) != 1 || recv(0, &ack, 1, MSG_TRUNC) != 1 ||
        ack != 'A' || stage() != 4) return 74;
    // The sole client has completed its synchronous calls, and will only
    // wait for the real death notification on the returned executor.
    std::puts("fp_remote_property_ack=1");
    return 0;
}
