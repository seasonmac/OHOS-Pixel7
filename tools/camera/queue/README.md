# Pixel 7 相机预览缓冲区

`preview_queue.h` 在 OHOS VDI 侧包装真实的 `BufferProducerSequenceable::producer_`。每条流持有一个 `panther::PreviewQueue`，由调用方串行调用 `Attach(info.bufferQueue_)`、`Push(bytes, size, timestampNs)` 和 `Detach()`。输入为紧密排列的 640×480 NV12，共 460800 字节，时间戳为正且可用 int64 表示。Push 只在调用期间读取源数据。

RequestBuffer 默认使用图形格式 YCBCR_420_SP。Push 第四个参数为 true 时使用 YCRCB_420_SP，保留 Y 并在复制时把 UV 转为 VU。AcquireAndRelease 的第三个参数也要设为 true，比较图样按 VU 提供。等待并关闭返回的 fence 后，优先使用 GetPlanesInfo 的两平面字节偏移和行距。仅在没有平面描述时使用本项目 Pixel 7 GBM 的线性布局约定，UV 起点为字节行距乘以 480。平面描述存在但不合法时拒绝写入。受保护缓冲区不参与 CPU 拷贝。写入由 DMA_BUF_IOCTL_SYNC 包围，只写可见行，完成后 FlushBuffer。已申请的缓冲区若等待、拷贝、同步或提交失败则调用 CancelBuffer。

`loopback.h` 用于本地验证。先调用 `PreviewLoopback::Open()`，以 `Producer()` 创建流。每次单帧提交后调用 `AcquireAndRelease()` 校验时间戳、格式及布局并释放。仅合成帧测试传入已知图样指针和长度以额外比对内容。保持回环对象存活至释放流后。无需显示窗口，无帧文件输出。

## 复测

在仓库根目录执行以下命令。主机测试包含不同 Y/UV 行距、填充保护、平面重叠、容量不足、整数边界、空指针、就绪和超时栅栏及描述符回收。

```sh
mkdir -p out/trio2/queue
c++ -std=c++17 -Wall -Wextra -Werror -O2 tools/camera/queue/test.cpp -o out/trio2/queue/test
out/trio2/queue/test
bash tools/camera/queue/build.sh out/trio2/driver-ref out/trio2/queue
```

交叉编译使用 SDK 23、系统 libc++ 的 __h 命名空间、同源 camera_host_service 的头文件路径，默认从 out/p2-meta/images/system.img 提取依赖，可通过 SYSTEM_IMG 指定镜像。VDI 链接 chipset-sdk-sp/libsurface.z.so，构造回环队列的 host 还需 chipset-sdk/libbuffer_producer_sequenceable_1.0.z.so。

将 queue-probe 部署至设备测试目录后在该目录执行以下命令。

```sh
LD_LIBRARY_PATH=/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk timeout 10 ./queue-probe
```

首轮真机测试记录为 `queue=verified nv12=640x480 synthetic=8 acquired=8 released=8`，退出码 0。该项确认真实 Surface 队列及合成帧内容往返。相机传感器采集、VDI 回调和应用上屏需要分别验证。

当前探针在同一队列交替验证 NV12 和 NV21 各 8 帧，成功标记为 `queue=verified size=640x480 nv12=8 nv21=8 acquired=16 released=16`。
