# Pixel 7 相机 HDI 与 LWIS 缓冲区

2026-12-25，Pixel 7 panther，OHOS 7.0.0.39，内核 6.1.162，hdr01，启动 23855815-64f8-41f9-b707-f2723b8a2554。真机通过 OH_NativeBuffer 与四个 LWIS 硬件节点间的 DMA-BUF 映射和释放。**Camera API 仍未枚举到设备，预览、拍照和录像未通过验收。**

## 分层结果

- [三个传感器](lwis.md#fence01-传感器总线回归)各三次读取均为 0x08e1、0x30a1、0x0386，测试前后 top、CSI 和三个传感器均为关闭状态。
- OH_Camera_GetCameraManager 成功，OH_CameraManager_GetSupportedCameras 返回 7400101，数量 0。释放 manager 成功。HDF 服务列表中没有本机相机服务。系统 camera_service 保持 PID 965。
- 真机存在 libcamera_host_service_1.0.z.so 和 V4L2 适配库，缺少 /vendor/etc/hdfconfig/camera_host_config.hcb，现场未见 LWIS 相机 VDI。核对产品源码 drivers/peripheral/camera/hdi_service/v1_0/src/camera_host_service.cpp，GetVdiLibList 读取 vdiLibList，随后 HdfLoadVdi 加载各实现。直接配置 V4L2 不能驱动本机 LWIS 链路。必须实现真实的 VDI、设备和流操作，配套 HCB 及 HDF 主机注册。只读到传感器标识不能宣称支持任何图片流格式。

## 缓冲区复测

从仓库根目录使用 SDK 23 和已校验的 lwis_commands.h。仅在相机空闲时执行。脚本通过 HDC 绑定指定设备，校验上传文件的摘要，退出时清除临时目录。

```bash
LWIS_INCLUDE=out/p1-camera bash tools/camera/build.sh
bash tools/camera/run.sh "$serial" dma >out/p1-trio/dma.log
python3 -m tools.camera.dma out/p1-trio/dma.log
python3 -m unittest discover -s tests -p test_camera_dma.py
```

探针用 OH_NativeBuffer_Alloc 申请 1280×720 双格式 DMA-BUF，通过 OHNativeWindowBuffer 取得文件描述符。每轮按顺序在四个节点各执行一次 DMA_BUFFER_ENROLL、DMA_BUFFER_DISENROLL，检查非零映射、驱动返回值、操作前后设备空闲、关闭与缓冲区释放。未打印地址、未读写画面、未提交硬件事务、未上电传感器。映射成功只证明驱动能导入该内存，尚未验证实际 DMA 传输、像素内容、ISP 管线或异步栅栏。

| 分配格式 | 字节步长 | 分配字节 | CSI | G3AA | ITP | MCSC |
|---|---:|---:|---:|---:|---:|---:|
| NV12 | 1280 | 1384448 | 3/3 | 3/3 | 3/3 | 3/3 |
| RGBA8 | 5120 | 3686400 | 3/3 | 3/3 | 3/3 | 3/3 |

日志位于 out/p1-trio，camera.log 记录传感器与空闲状态，list.log 记录原生枚举，hdf.log、hosts.log 记录服务及文件，dma.log 记录 24 次导入和释放。探针 SHA-256 为 6895fac19769caf784f046fbb188be8abdeecc2397f12da18a257cb0eaba86a1。下一步需要匹配 panther 的传感器模式、CSI 通道与 ISP 配置，按硬件完成事件验证单帧输出，再将已验证的输出能力交给 VDI。

普通 HAP 冷启动三次，三个独立进程均返回 Camera count=0 front=0 back=0，见 out/p1-trio/camera-hap.log。

## CP2A 相机配置

[服务器旧版 vendor 来源](fingerprint.md#cp2a-用户态对照)中的 apex/com.google.pixel.camera.hal.apex 含 ext4 载荷。VINTF 声明 AIDL v4 ICameraProvider/internal/0，库包括 liblyric_hwl.so 和 libgoog_catpipe.so。载荷 /etc/lib64/camera/ 有 panther_rear_nagual_normal、panther_rear_sandworm_wide、panther_front_dokkaebi_normal 和 panther_fallback_map 的 binarypb 配置。可对照三个传感器和不同流模式，尚未建立配置与 LWIS 设备的一一对应关系。
