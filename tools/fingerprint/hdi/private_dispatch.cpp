// This DSO is loaded only after the private, read-only HAL child has exited.
// Driver and client proxy have overlapping Get() exports: load the proxy last.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <dlfcn.h>
#include <hdf_device_desc.h>
#include <hdf_sbuf_ipc.h>
#include <iremote_object.h>
#include <message_parcel.h>
#include <fingerprint_auth/v2_0/ifingerprint_auth_interface.h>
#include <cstdio>
#include <cstring>
#include <sys/stat.h>
#include "cp3a_geometry.h"

#ifdef PANTHER_PAIR

#include <atomic>
#include <ipc_object_stub.h>
#include <ipc_skeleton.h>
#include <pthread.h>
#include "pair_context.h"

#endif
namespace {
namespace fp = OHOS::HDI::FingerprintAuth::V2_0;
using OHOS::MessageParcel;
using Object = OHOS::sptr<OHOS::IRemoteObject>;
using Stage = unsigned (*)();
constexpr char driver[] = "/vendor/lib64/libfingerprint_auth_driver.z.so";
constexpr char stub[] = "/vendor/lib64/libfingerprint_auth_stub_2.0.z.so";

constexpr char getImpl[] = "_ZN4OHOS3HDI15FingerprintAuth4V2_025IFingerprintAuthInterface3GetEb";
#ifndef PANTHER_PAIR
constexpr char proxy[] = "/system/lib64/libfingerprint_auth_proxy_2.0.z.so";
// Static GetProperty_ in the hash-pinned all_in_one_executor_proxy.h.
using PropertyCall = int32_t (*)(const std::vector<uint64_t> &, const std::vector<int32_t> &, fp::Property &, Object);
constexpr char getProperty[] = "_ZN4OHOS3HDI15FingerprintAuth4V2_021AllInOneExecutorProxy12GetProperty_"
    "ERKNSt3__h6vectorImNS4_9allocatorImEEEERKNS5_IiNS6_IiEEEERNS2_8PropertyENS_4sptrINS_13IRemoteObjectEEE";

#endif
bool origin(const void *p, const char *path)
{
    Dl_info info{};
    struct stat a{}, b{};
    return p && dladdr(p, &info) && info.dli_fname && !stat(info.dli_fname, &a) && !stat(path, &b) &&
        a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}

#ifdef PANTHER_PAIR
#include "pair_server.h"
#else
int request(HdfDeviceObject &device, Stage stage)
{
    if (!device.service || !device.service->Dispatch || stage() != 2) return 24;
    MessageParcel data, reply;
    // The generated v2 proxy writes a token and a false output-buffer flag.
    if (!data.WriteInterfaceToken(fp::IFingerprintAuthInterface::GetDescriptor()) ||
        !data.WriteBool(false)) return 25;
    HdfDeviceIoClient client{};
    client.device = &device;
    auto *input = ParcelToSbuf(&data);
    auto *output = ParcelToSbuf(&reply);
    int rc = input && output ? device.service->Dispatch(&client,
        fp::CMD_FINGERPRINT_AUTH_INTERFACE_GET_EXECUTOR_LIST, input, output) : HDF_FAILURE;
    if (input) HdfSbufRecycle(input);
    if (output) HdfSbufRecycle(output);
    std::printf("list_rc=%d stage=%u\n", rc, stage());
    if (rc != HDF_SUCCESS || stage() != 3 || reply.ReadUint32() != 1) return 26;
    Object executor = reply.ReadRemoteObject();
    if (!executor || executor->IsProxyObject()) return 27;
    void *lib = dlopen(proxy, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { std::puts(dlerror()); return 28; }
    void *symbol = dlsym(lib, getProperty);
    if (!origin(symbol, proxy)) return 29;
    fp::Property property{};
    rc = reinterpret_cast<PropertyCall>(symbol)({}, {fp::SENSOR_INFO}, property, executor);
    std::printf("property_rc=%d stage=%u\n", rc, stage());
    if (rc != HDF_SUCCESS || stage() != 4 || property.sensorInfo != CP3A_WIDGET_INFO) return 30;
    std::printf("sensorInfo=%s\n", property.sensorInfo.c_str());
    return 0;
}
#endif
}

extern "C" __attribute__((visibility("default"))) int DispatchPantherProperty(Stage stage)
{
    void *handle = dlopen(driver, RTLD_NOW | RTLD_LOCAL);
    if (!handle) { std::puts(dlerror()); return 20; }
    auto **desc = static_cast<HdfDriverEntry **>(dlsym(handle, "driverDesc"));
    if (!origin(desc, driver) || !origin(*desc, driver) ||
        !origin(dlsym(handle, getImpl), stub) || stage() != 1) return 21;
    auto *entry = *desc;
    if (entry->moduleVersion != 1 || !origin(entry->moduleName, driver) ||
        std::strcmp(entry->moduleName, "drivers_peripheral_fingerprint_auth") ||
        !origin(reinterpret_cast<void *>(entry->Bind), driver) ||
        !origin(reinterpret_cast<void *>(entry->Release), driver)) return 22;
    HdfDeviceObject device{};
    int rc = entry->Bind(&device);
    std::printf("bind_rc=%d stage=%u\n", rc, stage());
    if (rc != HDF_SUCCESS) return 23;
    rc = request(device, stage);
    entry->Release(&device);
    std::puts("driver_released=1");
    return rc;
}
