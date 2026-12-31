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

[服务器旧版 vendor 来源](fingerprint.md#cp2a-用户态对照)中的 apex/com.google.pixel.camera.hal.apex 含 ext4 载荷。VINTF 声明 AIDL v4 ICameraProvider/internal/0，库包括 liblyric_hwl.so 和 libgoog_catpipe.so。载荷 /etc/lib64/camera/ 有 panther_rear_nagual_normal、panther_rear_sandworm_wide、panther_front_dokkaebi_normal 和 panther_fallback_map 的 binarypb 配置。

另用原厂 CP2A release 的 com.google.pixel.camera.hal.apex（SHA-256 为 f44ca7d1ecd4e3a27feecc7de34fd075fec0df57c12506806956b170aa10fed8）复核。该文件与旧版摘要不同，两份文件解析出的以下关联一致。按配置文件名中的传感器代号匹配 LWIS 节点，逐一核对 camera.log 的三轮读数，核对基础配置与分模式配置中相同的首字段。芯片读数来自真机，调参键来自原厂，二者含义不同。

| 原厂物理配置 | LWIS 节点 | 三轮读数 | 目标键 | fallback_map 组键 | 组键对应文件的模式后缀 |
|---|---|---|---|---|---|
| rear_nagual_normal | /dev/lwis-sensor-nagual | 0x08e1 | 26,3,8 | 26,6,19 | 720p_30fps_video_viewfinder_3p |
| rear_sandworm_wide | /dev/lwis-sensor-sandworm | 0x0386 | 27,3,8 | 27,3,8 | 1080p_30fps_video_viewfinder |
| front_dokkaebi_normal | /dev/lwis-sensor-dokkaebi | 0x30a1 | 28,3,8 | 28,3,12 | 1080p_30fps_video_liveshot |

文件名为 panther_物理配置_full_16_9_模式后缀.binarypb。以 sandworm 的 1080p30 video_viewfinder 为参照，保持后两项 3,8，在其余传感器的 fallback_map 中找相同组合。表内关系仅表示原厂调参表的分组，尚未追踪 HAL 实际选择顺序。六个文件的载荷类型均为 apcamera.whitechapel.TuningTreeSet。不能据此推断传感器寄存器、CSI 通道或可向应用承诺的输出尺寸。

Linux 端需要 Python 3.8 以上且有 os.memfd_create 和 debugfs。将原厂 APEX 路径作为首个参数传入，载荷只在内存中展开，debugfs 只读。若日志在本机，可通过 SSH 仅传回关联表。以下命令从仓库根目录运行，先将 BUILD_HOST 设为构建主机，将 CAMERA_APEX 设为服务器上无空格的原厂 APEX 绝对路径。

```bash
set -o pipefail
ssh "$BUILD_HOST" "python3 - '$CAMERA_APEX'" < tools/camera/profiles.py |
  python3 tools/camera/profiles.py - --identity out/p1-trio/camera.log
python3 -m unittest discover -s tests -p 'test_camera*.py'
```

## fth-pps01 真实 LWIS 接入

启动 38ec3c97-ca30-4dd7-9e85-dd672cea4b03。out/cp2a/boot1 下三颗传感器 ID 各三次相同，DMA 导入与释放 24/24 通过，camera_service 保持 PID 988。原生枚举仍返回 7400101，普通 HAP 三次独立启动均为 Camera count=0 front=0 back=0。

[CP2A 复测](cp2a-runtime.md)对原厂库调用 CreateCameraProviderHwl。确认 bootconfig 的 platform=gs201、hw.soc.rev=2、hardware=panther、revision=MP1.0，在探针内提供这些属性和原厂构建类型 user。载入 52 个经筛选的 APEX 配置文件。仅配置时首先缺 /dev/lwis-dpm。--lwis 在新挂载和网络命名空间内把真机 24 个 LWIS 节点映射进隔离目录，退出时复核节点空闲。驱动通过后原厂库要求 /dev/binder。

--binderfs 使用独立 Binder 实例，未连接宿主服务管理器，服务缺失返回不可用。out/cp2a/hwl10.log 中已出现 LWIS 事件线程，35 秒仍未返回非空 provider。当前版本超时为 15 秒。加 HWL_LOCAL_SENSOR=1 后进程内传感器接口返回空列表，不产生样本。out/cp2a/hwl.log 仍有 com.google.pixel.camera.services.binder.IServiceBinder/default 多次查询、RebindLoop 线程等待，最终 exit=142。两轮结束后均为 idle=24 bound=0，系统服务与启动 ID 未变。此步骤未启流，未拍照。

随后对工厂创建线程在第 2、7、12 秒采样，三次均停在 usf_spectral_api.so 的 UsfApiImpl::Connect 与 UsfPrecondition::Wait。IServiceBinder 的查询与此并行。CP2A 的 system_ext 中可找到 PersistentBackgroundCameraServices APK 及对应的 VINTF 声明。探针只在本进程设置 vendor.camera.debug.enable_spectral=false，保留宿主 USF 的设备所有权。继续进入 HdrnetV2Node 时，Mali 库读取自身命令行失败。探针为当前进程和线程的精确 cmdline 路径提供真实命令行的只读内存流，不挂载宿主 procfs。

## CP2A 原厂 HWL 真机枚举

在 fth-pps01 工程机的独立挂载空间内，CP2A 的 CreateCameraProviderHwl 首次成功返回，GetCameraIdList 返回 0、两个不同 ID 0 与 1。进程退出码为 0。24 个 LWIS 节点全部恢复空闲，固件路径恢复到原值。此步骤未向 OHOS Camera HDI 注册设备。

- 真实加载 Janeiro 和 GXP，分别核验 261、295 项 CRC。内核确认 Janeiro 生产固件版本 1.0 895567958。仅开放普通 DMA-BUF 堆、Mali、相机和两个计算设备，不使用人脸认证专用设备。
- 独立 binderfs 没有 Android 服务管理器。Edge TPU 原厂编译服务缺失时，默认分割器在 xeno_dsp_segmenter.cc:623 退出。单独关闭 Rectiface 仍失败。通过 Lyric 的 persist.vendor.camera.segmenter.enable_dsp=false 在探针进程内选用 OpenCL 后成功枚举。人像模型仍有图编译错误，光谱路径关闭，不能据此验收成像质量。
- 使用原厂 CP2A 压缩包，在有 debugfs 的构建机运行 janeiro_extract.py。输出 tar 中 janeiro.ko、edgetpu-janeiro.fw 放入工作目录的 janeiro 子目录，gxp.ko 与四个 gxp_fw_core 文件放入 gxp 子目录。hwl_edge.py 的标准输出保存为 hwl-edge.tar。所有厂商二进制均留在私有工作区。

```bash
HWL_CL_SEGMENTER=1 HWL_GXP=1 HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 \
  bash tools/camera/hwl.sh "$serial" out/cp2a --mali
```

本命令要求设备空闲并会临时加载模块。已加载同一组模块时，使用已核验的启动 ID 设置 HWL_REUSE_BOOT，脚本还会核验内核模块身份。Janeiro 注册的温控回调没有配对注销路径，结束后通过普通重启清理两个模块，不做热卸载。检查启动 ID 变化、两个模块消失、固件路径恢复，确认 HDC、桌面与相机服务重新运行。

### CP2A 静态相机能力探针

在上面的枚举命令前增加 `HWL_METADATA=1`，保留同样的设备隔离和模块清理条件。只做本地编译时把序列号替换为 `--check`。该模式仅适用于已核验的 arm64 CP2A 库。Mali 的次设备号会随启动顺序变化，校验时按本次 sysfs 记录逐一匹配绑定的节点。通过 libgooglecamerahal.so 的 CameraProvider::Create 接管 HWL 对象，在原厂初始化流程中注册厂商标签并获取分配器。随后按枚举 ID 逐一调用 CreateCameraDevice 和 GetCameraCharacteristics。每次读取后用原厂库释放元数据和设备，再处理下一个 ID。没有调用 CreateCameraDeviceSession、配置流或请求拍摄。

离线复核单次完整日志和校验器负例可执行以下命令。

```bash
python3 tools/camera/hwl.py out/cp2a/hwl.log --janeiro --gxp --cl --metadata
python3 -m unittest discover -s tests -p 'test_camera*.py'
```

校验要求枚举到 0、1，前后各一个，四个标准标签查询成功，方向合法，有效区域宽高为正。输出格式和尺寸逐条核对计数，并检查设备逐个释放。原厂声明的输出组合只适合作为后续 HDI 能力映射和选流的依据，实际出帧及普通应用访问还需单独验证。

在 fth-pps01 的 `jan12.log` 中，直接创建 HWL 设备成功，随后查询静态特征返回 -38。改用原厂 CameraProvider::Create 完成初始化后，`jan13.log` 的两次创建、四项标签查询和设备释放全部通过。退出码为 0，24 个 LWIS 节点恢复空闲，固件路径恢复。

| ID | 位置 | 方向 | 有效区域 | 元数据条目 | 输出组合 | 最大 YUV 420 888 |
| --- | --- | --- | --- | ---: | ---: | --- |
| 0 | 后置 | 90° | 4080×3072 | 121 | 134 | 4080×3072 |
| 1 | 前置 | 270° | 3440×2448 | 110 | 110 | 3440×2448 |

两个 ID 的格式 35 均含 640×480、1280×720、1920×1080。静态输出组合为格式和尺寸的有序对，不代表可同时启用的流数量。

### 独立空会话检查

仅在明确需要打开设备时，在静态探针参数之外再设置 `HWL_SESSION=1`。该模式可能给传感器上电。它在每台设备元数据读取成功后调用原厂 CameraDevice::CreateCameraDeviceSession，并在释放设备前调用 CameraDeviceSession 的删除析构函数。不开流，不发采集请求。离线复核需额外传入 `--session`，每个 ID 分别要求创建成功、对象非空和释放标记。

首次建立后摄会话时，libui 查找 IAllocator/default 失败，进程报 `gralloc-mapper is missing`。打开 `HWL_MAPPER=1` 后，进程内使用 CP2A 的原厂 GrallocAllocator 对象及其本地 Binder 接口。libui 查到原厂返回的 pixel 后缀，加载 mapper.pixel.so。该模式不向系统注册任何服务，不改变宿主图形栈，也不替换实际分配方法。

从已经校验的 CP2A 原厂压缩包中取出 vendor.img，设为 `$cp2a_vendor`。使用 debugfs 在本地私有目录提取三份库。构建脚本分别校验这三份库的摘要，设备端另核对既有 libui.so 和 allocator-V2-ndk.so。HWL_REUSE_BOOT 的要求和模块重启清理规则与前文相同。

```bash
umask 077
bash tools/camera/extract-hwl-mapper.sh "$cp2a_vendor" out/cp2a/mapper
HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 HWL_GXP=1 \
  HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 \
  bash tools/camera/hwl.sh "$serial" out/cp2a --mali
python3 tools/camera/hwl.py out/cp2a/hwl.log --janeiro --gxp --cl --metadata --session --mapper
```

本轮真机在 ID 0 的会话创建期间记录了 allocator pixel local=1 和 mapper pixel loaded。ID 0、1 均返回 rc=0 和非空会话，按顺序释放会话和设备。探针退出码 0，LWIS 空闲 24 个，固件路径恢复。未配置流，尚未验证图形缓冲区分配、图像输出、预览、照片或录像。

### 独立配置和单帧模式

额外打开 `HWL_CONFIGURE=1` 时，探针在每个会话中分别申请一个 640×480、格式 35 的输出流。必须由原厂 ConfigureStreams 返回唯一一个流，流编号与格式一致，最大缓冲区数大于零。默认不发采集请求。

原厂电源控制器在配置阶段查询 Pixel IPowerExt。jan18 的崩溃栈定位在 liblyric_hwl.so+0xc7a230。本地 Binder 不支持进程死亡通知，原厂库在注册失败时清空扩展对象，随后解引用空指针。jan20 对比同一接口，进程内 linkToDeath 为 -38，独立子进程的远程代理返回 0。该子进程在降权和核验私有 binderfs 后启动，仅作为该私有实例的上下文对象。所有功耗模式和加速提示均明确报告不支持，设置调用返回不支持错误。不会连接或注册到宿主 Binder。

采集还需要独立开关 `HWL_FRAME=1` 和用户授权。每个会话仅提交一个 640×480 预览请求，通过原厂缓冲区分配器获取内存。只核对帧计数、快门时间戳、缓冲区状态和释放栅栏，完成后 Flush 并释放会话。探针不映射、读取、保存或传输图像内容，不使用麦克风。离线验证时按启用的模式分别追加 `--configure` 和 `--frame`。

`jan23.log` 的配置验证启用了 `HWL_NO_RECTIFACE=1`，在诊断进程中请求跳过人像矫正、分割、视频背景虚化和预热推理。此配置能避免配置期的预热，采集阶段仍会尝试构建分割模型。后摄与前摄均返回流 0、格式 35、max_buffers 8、producer_usage 131072、consumer_usage 0。每路只配置一个输出，两个会话串行执行。该结果不涵盖人像处理、稳定录像、多摄标定或 OHOS Camera HDI。

ABI 核对参考 Android 的 [HAL 类型声明](https://github.com/LineageOS/android_hardware_google_camera/blob/lineage-24.0/common/hal/common/hal_types.h)和[会话回调顺序](https://github.com/LineageOS/android_hardware_google_camera/blob/lineage-24.0/common/hal/google_camera_hal/camera_device_session.h)，实际偏移按 CP2A AIDL 服务和原厂 libgooglecamerahal.so 调用点验证。CP2A 的 Stream 和 HalStream 均为 80 字节，CaptureRequest 为 136 字节，SetSessionCallback 使用七个 48 字节的回调槽。更换原厂版本后须重新核验。

另有可选的 `HWL_COMPILER=1` 诊断路径。在私有工作目录 compiler 子目录放入同一 CP2A vendor.img 的 /lib64/libedgetpu_tflite_compiler.so 和 /lib64/com.google.edgetpu_vendor_service-V2-ndk.so。脚本校验摘要，使用原厂编译器的版本查询、编译和缓存接口，并将失败状态传回调用方。该选项将进程初始化在内的总超时从 15 秒延长至 45 秒，单帧等待仍限定为 2.5 秒。jan23 未使用该选项。

在 jsvm03 实测配置时，管线先因隔离目录缺少随机设备退出。将真实字符设备 1:9 只读绑定到私有 /dev/urandom，并核对 inode 后，管线进入分割模型初始化。首帧模式须为热管理回调明确返回服务不可用，留空会触发 bad_function_call。单独增加 ashmem 节点无效，已移除该绑定。

`jan25.log` 至 `jan28.log` 的后摄请求得到 allocation=0、managed=1、accepted=1，但 SegmenterCreating 在 xeno_gpu_segmenter.cc:619 终止。编译器返回版本 7，首次查缓存返回 5，随后模型共享内存创建失败。探针在私有 libandroid.so 中增加基于 memfd 的 ASharedMemory 接口。HAL 管理的流可按返回的 max_buffers 预取至多 8 个缓冲区，未用缓冲区的归还不计为图像。上述日志均不包含成功的帧完成标记，前摄采集也未验收。

### rcp01 真机双摄各一帧

在私有进程中以 RTLD_GLOBAL 加载 libandroid.so，并从主程序导出 ashmem_create_region，转交给同一 ASharedMemory_create。这样原厂库在 RTLD_DEFAULT 查询时就能命中 memfd 实现。jan29 在 6b29f4c4 启动上记录 6 次非缓存编译成功。使用前述同一套 CP2A 依赖，在尚未加载 Janeiro 和 GXP 的启动上执行以下命令。

```bash
HWL_FRAME=1 HWL_COMPILER=1 HWL_CONFIGURE=1 HWL_NO_RECTIFACE=1 \
  HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 HWL_GXP=1 \
  HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 \
  bash tools/camera/hwl.sh "$serial" out/cp2a --mali
```

| 镜头 | 640×480 YUV 完成帧 | 快门时间戳 ns | 借出和归还 | 缓冲区错误 | Flush |
|---|---:|---:|---|---:|---:|
| 后摄 0 | 1 | 64228704076 | 2 / 2 | 0 | 0 |
| 前摄 1 | 1 | 64576909919 | 2 / 2 | 0 | 0 |

两个会话均已释放，退出码 0，24 个 LWIS 设备空闲，固件路径恢复。临时加速器随之后的重启清理。未检查图像内容，不能由此判定曝光、色彩、画质或连续预览稳定性。原厂统计日志和部分辅助处理仍有报错，系统 CameraKit 尚未接入。

### OHOS VDI 1.0 隔离加载和能力查询

2026-12-26，gnss01 的 system 和 vendor，6.1.162 临时内核，启动 d5a7390f。系统 NDK 枚举仍为 7400101、0 台，见 out/trio2/reboot-cameras.log。此前 rcp01 的双路出帧日志只用于生成此机的静态能力。当前进程另行核对三个 LWIS 传感器的字符设备和 sysfs 设备号，不能据此推断本次启动已出帧。

以下在仓库根目录执行。配置工具使用 GNSS 测试中生成的 hc-gen，目标目录须不存在。头文件提取使用服务器已完成的 panther 构建和 ninja 依赖表。

```bash
python3 -B tools/camera/host/build.py out/trio2/gnss-hdi/hc-gen out/trio2/gnss01/vendor.img out/trio2/camera-config01
bash tools/camera/vdi/fetch.sh out/trio2/camera-ref-recheck
python3 -B tools/camera/vdi/check_report.py out/trio2/jan29.log
bash tools/camera/vdi/build.sh out/trio2/camera-ref-recheck out/trio2/host-probe out/trio2/jan29.log
bash tools/camera/host/build.sh out/trio2/camera-ref-recheck out/trio2/host-probe
cp out/trio2/camera-config01/camera_host_config.hcb out/trio2/host-probe/
bash tools/camera/host/run.sh "$serial" out/trio2/host-probe
```

新增 camera_host 序号 11，原有 11 个宿主的配置保持不变。相机 HCB 的 vdiLibList 仅含 libpanther_camera_vdi.z.so。三份配置只完成离线核验，未刷入。加载探针在自己的挂载命名空间建立临时 /vendor/lib64，仅绑定候选库，降至 camera_host 的 UID/GID 3028 后调用系统 HdfLoadVdi。没有调用系统的 CameraHostService 工厂或打开传感器。

out/trio2/host-probe/host.log 中版本 1，ID 0 与 1 各 129 字节。用设备 libmetadata.z.so 反序列化并核对位置、朝向、有效阵列、流配置和格式，重复读取字节一致，未知 ID 被拒绝。只描述已验证的 640×480 YUV。HdfCloseVdi 后进程退出，临时文件已清理，原系统 camera_service PID 不变。最终库 SHA-256 为 55174161aa0c8443169b2851bcf40cdc16455d27530ba5ca52664a12daaa4efa。

尚需接入实际会话、回调、流控制和缓冲区交接，再启用系统注册。该版 OpenCamera、事件回调注册和闪光灯控制均不支持。后续回调版见下。

### 回调版与系统驱动分发

2026-12-26，Pixel 7，6.1.162。按上节命令使用新目录重新取头文件，fetch.sh 同时取 CameraHostService 和 camera_host_driver 的编译依赖。回调版 VDI SHA-256 为 86948d225aea1f16cfb6ea3085292f9df59677e626060b34bae469e98b6833a8。

- 启动 576637cc 和 082f6bd3，均先拒绝空回调，再注册和替换有效回调，枚举两路并重复核对能力，最后卸载。两对象释放计数为 2，未发送初始事件。原始记录在 out/trio2/driver-test/callback.log 和 host.log。回调的持有方为加载模块，销毁时先释放回调，避免回调所持宿主引用造成循环。
- 当前只在查询时采样设备状态。完成枚举后，三个设备及其 sysfs 节点都消失且父目录可读，才通知不可用。未在真机拔除传感器，未实现后台监听或恢复通知。主机八线程并发、重入和释放测试通过。
- 启动 082f6bd3，第二个隔离进程载入 /vendor/lib64/libcamera_host_service_1.0.z.so，私有挂载 camera_host_config.hcb 和 VDI。降权后使用 driverDesc 的 Bind，返回 0。调用实际 Dispatch，命令 2 返回 lcam001 和 lcam002，命令 3 各返回 129 字节。解码位置、朝向、有效阵列、640×480 流和格式通过，随后执行 Release。系统 camera_service 的 PID 未改变。回调注册在 VDI 层独立测试，未通过远程 HDI 发送回调对象。
- 此探针只测进程内分发，不调用需要真实设备管理器的 Init，也不注册服务。未打开相机、读取帧或使用麦克风。下一步是通过真实设备和流对象接通 CP2A 会话、请求及缓冲区归还，再验证 CameraKit。不能将进程内枚举结果计为应用预览。

### VDI 打开与关闭 CP2A 会话

2026-12-26，启动 082f6bd3，6.1.162。上节的隔离驱动分发测试仍然单独运行。这里以 OHOS 原生探针调用 VDI 的 OpenCamera，使用 fork 前建立的私有 SOCK_SEQPACKET 通道，把请求发给原有隔离环境内的 Bionic 工作进程。两端各自持有文件描述符 198，无监听套接字。工作进程校验 ID 在实际枚举结果中，创建 CameraDevice 并读取特征，只有原厂 CreateCameraDeviceSession 成功且返回有效指针才确认打开。关闭应答在会话和设备均析构后发送。通道异常时关闭连接，不重试不确定的请求。此路径不启用 HWL_CONFIGURE 或 HWL_FRAME。

使用前述 CP2A 输入、已验证双路出帧记录和包含 camera_host_driver 编译依赖的头文件集。以下命令只适用于未加载 Janeiro/GXP 的正常启动，沿用前文的模块和重启清理要求。

```bash
bash tools/camera/vdi/build.sh out/trio2/driver-ref out/cp2a/bridge out/trio2/jan29.log
bash tools/camera/host/build.sh out/trio2/driver-ref out/cp2a/bridge
HWL_BRIDGE=1 HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 \
  HWL_GXP=1 HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 \
  bash tools/camera/hwl.sh "$serial" out/cp2a --mali
python3 -B tools/camera/bridge/check.py out/cp2a/hwl.log
```

实测日志 out/trio2/session01.log。两路均先拒绝无回调和无效 ID，原厂打开成功后 VDI 返回 0 和有效设备。持有期间重复打开返回 CAMERA_BUSY（-1），Close 返回 0，再次关闭为 CAMERA_CLOSED（-5）。工作进程已回收，两份宿主回调均释放，未产生帧请求。24 个 LWIS 节点恢复空闲，固件路径恢复。本次只允许一个活动会话，未实现流操作、设备参数和采集结果回调。进程间只传输命令和状态，不传图像。

通信故障测试使用 `bash tools/camera/bridge/test-linux.sh "$OHOS_BUILD_HOST"`，只传输通道头和测试源码，在服务器临时目录编译，结束清理。Linux 上已验证正常应答，拒绝错误操作码、相机 ID、协议标记、失败状态、断开和超长报文。Mac 不支持该 Unix 域套接字类型。手机可用 `bash tools/camera/bridge/test-device.sh "$serial" out/trio2/session-test` 单独验证通信，无须加载相机模块。

### 预览配置候选（尚未通过真机端到端验证）

在上节 HWL_BRIDGE=1 的命令上增加 HWL_CONFIGURE=1 和 HWL_NO_RECTIFACE=1，保留原有会话、分配器和私有 Binder 环境。先以 --check 替代序列号，离线检查构建。必须使用新编译的 VDI 和宿主探针。仅在可正常重启清理临时模块的开发机上运行。手机启动槽未标记成功时不要依赖反复重启清理模块。

VDI 只接受 NORMAL、空模式设置、单路 640×480 YUV、非隧道且无缓冲队列的 PREVIEW。探针用流 ID 1，CP2A 侧对应原厂流 0。CommitStreams 发送命令 3，工作进程在实际 ConfigureStreams 返回唯一匹配流后才传回最大缓冲数，OHOS GetStreamAttributes 与该值必须相同。单次打开只允许一次实际配置尝试，ReleaseStreams 释放逻辑流，关闭设备时销毁物理管线。此模式只做配流，单帧验证需额外启用下节开关。HWL_BRIDGE 与 HWL_FRAME 不能同时使用。

候选已交叉编译，离线检查通过。Linux 通道测试新增错误操作码、错误相机 ID、零与越界缓冲区上限检查。日志校验要求双路 HAL 配置返回、VDI 返回上限一致、释放和工作进程回收。旧版仅打开与关闭的 session01.log 不满足本轮判据。主机并发单元测试及日志解析样例均不能证明手机配流成功。

### 单帧送入 OHOS Surface

在 Pixel 7 启动 37de4ab3 上验证。下列命令不访问相机硬件。ref 是 fetch.sh 提取的同版本头文件目录，camera-config01 来自前述配置构建。

```sh
ref=out/trio2/driver-ref
d=out/trio2/vdi-preview
mkdir -p "$d"
bash tools/camera/queue/build.sh "$ref" out/trio2/queue
bash tools/camera/queue/run.sh "$serial" out/trio2/queue
HWL_PREVIEW=1 bash tools/camera/vdi/build.sh "$ref" "$d"
HWL_PREVIEW=1 bash tools/camera/host/build.sh "$ref" "$d"
cp out/trio2/camera-config01/camera_host_config.hcb "$d/"
HWL_PREVIEW=1 bash tools/camera/host/run.sh "$serial" "$d"
```

- out/trio2/queue/queue.log 记录 8 帧合成图样通过 YUV 打包、密封 memfd、SCM_RIGHTS、Surface 逐行比对及释放，时间戳匹配，子进程已回收。
- out/trio2/vdi-preview/host01.log 与 host.log 记录两轮 source=synthetic。ID 0 和 1 均完成打开、流配置、挂接、单帧采集、回调时间戳比对、释放和关闭。系统驱动分发正常，camera_service PID 保持不变。首次失败时 RequestBuffer 返回 50002000，私有挂载遮住 libmapper_service_1.3.z.so。只读保留原 passthrough 目录后 UID 3028 无额外组即可通过。
- 原厂联测需把本次 probe 和 libpanther_camera_vdi.z.so 放入 out/cp2a/bridge，上一节配流命令再加 HWL_PREVIEW=1 和 HWL_COMPILER=1。仅离线 --check 已通过。命令 4 要求原厂返回的缓冲区全部归还且 fence 就绪，按实际输出 ID 读取三平面，转换为 NV12。每路只做一次非重复请求，像素只经内存传递。验收必须同时满足原厂帧记录、队列归还和快门时间戳一致。合成测试不能替代原厂联测或 CameraKit 上屏。

### 同一会话的八次预览请求

在上述构建命令中使用 d=out/trio2/vdi-burst。执行以下两轮，第二轮确认单帧模式仍可工作。

```sh
HWL_PREVIEW=1 HWL_BURST=1 bash tools/camera/host/run.sh "$serial" "$d"
cp "$d/host.log" "$d/burst.log"
HWL_PREVIEW=1 bash tools/camera/host/run.sh "$serial" "$d"
```

启动 37de4ab3，ID 0 在配流后 AttachBufferQueue，ID 1 在 CreateStreams 传入队列并设置 tunneledMode。两路各 8 帧合成 NV12 通过跨进程传递、Surface 逐行比对、快门时间戳核对和归还，重复挂接被拒绝，错误流 ID 不会释放现有队列，第 9 次请求返回 CAMERA_BUSY。释放流时能解绑创建时传入的队列。随后两路单帧复测通过。日志为上述 burst.log 与 host.log。固件和真实镜头均未参与此次测试。

原厂候选在 HWL_PREVIEW=1 基础上显式增加 HWL_BURST=1 才请求每路 8 帧。单次打开复用原有硬件缓冲池和 ID，每次请求更新帧号，等待 Flush、所有返回位与 fence，拒绝时间戳倒退。构建及 --check 已通过。实际相机回调和复用仍需真机联测。此模式每帧发起一次非重复 Capture，尚无 Capture(repeat=true) 或持续预览帧率数据。

### CameraKit 配置与预览格式

启动 37de4ab3，按上一节命令使用 d=out/trio2/vdi21。单帧与八帧记录分别在 host0.log、host1.log。仅在隔离进程加载 VDI，未注册全局相机服务。

- CameraManager 会为普通调用者筛除 NV12。预览版声明 640×480 的 NV21 与 NV12，元数据值分别为 3、4。流操作接收对应的图形格式 25、24，并原样返回 overrideFormat。HAL 仍配置原厂 YUV 35。队列在需要 NV21 时只交换色度字节顺序。
- VDI 和系统驱动分发均验证前后摄各 9 项能力，包含内置类型、普通模式和当前未提供闪光灯控制的声明。把能力解码后重新序列化为 213 字节的 modeSetting 能完成配流，截断数据和另一摄像头的设置均被拒绝。
- ID 0 在提交后挂接，ID 1 随流创建时绑定。两路各验证 1 帧 NV12 和 8 帧 NV21，使用不同的 U/V 图样逐字节检查。独立队列还在同一 Surface 交替提交 16 帧，见 out/trio2/queue21/queue.log。上述均为合成输入。
- CP2A 的 --check、原始 jan29.log 和八组损坏日志验证通过。仍需真实传感器联测、设备设置和结果回调、可取消的重复采集、全局 CameraKit 枚举和 HAP 上屏。

## 37de4ab3 隔离重复请求

在 7.0.0.39、6.1.162 临时内核上用合成 NV21 测试系统 Surface。复测使用新输出目录，serial 指向目标 Pixel 7。

```sh
d=out/trio2/repeat02
mkdir -p "$d"
cp out/trio2/camera-config01/camera_host_config.hcb "$d/"
for part in vdi host; do
    HWL_PREVIEW=1 bash tools/camera/$part/build.sh out/trio2/driver-ref "$d" || exit 1
done
HWL_REPEAT=1 HWL_BURST=1 HWL_PREVIEW=1 bash tools/camera/host/run.sh "$serial" "$d"
```

repeat1.log 至 repeat3.log 三轮均通过。ID 0 在第三次快门回调中取消，结束计数 3，重新请求完成 5 帧。ID 1 关闭快门通知，Surface 收到 8 次事件，逐帧核验内容和时间戳。默认请求为 247 字节，拒绝静音黑帧请求以免输出真实图像。线程回收和驱动释放通过。single.log 和 burst.log 覆盖原有非重复路径。

仅支持每次打开最多 8 帧、单路 640×480。原厂 HWL 重复请求仅做构建检查，仍需验证传感器到 Surface、非默认设置、结果回调和系统 CameraKit 应用预览。

## 37de4ab3 结果订阅与静音

沿用上一节命令，改用 d=out/trio2/result01。两次真机回环见 first.log 和 second.log。ID 0 订阅 PER_FRAME，ID 1 订阅 ON_CHANGED。每个 ID 收到 8 次 OnResult，逐帧核对回调时间、单项 OHOS_SENSOR_INFO_TIMESTAMP 的 INT64 值和 Surface 消费时间，取消订阅后结果列表为空。第一次开发测试错误地将 INT64 写为类型号 3，在首帧失败，改用系统头文件的 META_TYPE_INT64 后通过。

仅在预览版提供时间戳。单项 MUTE_OFF 设置可用，SOLID_COLOR_BLACK 返回不支持并阻断后续请求，直至解除静音。此处使用合成帧，尚未验证物理传感器时间戳、其他结果标签和系统应用预览。

## 37de4ab3 缓冲归还和超时

原厂回调内逐个等待释放围栏会阻塞其他缓冲归还。改为回调复制描述符，在 Flush 后锁外统一等待，归还窗口为 1850 ms，帧预算 7500 ms。SIGURG 中断轮询时保留截止时间。仅双路八帧真实预览增加总超时。厂商同步调用自身阻塞时，仍需外层超时保护。

out/trio2/drain-agent 下 NDK 和 OHOS 交叉编译通过。nv12_pool_test、nv12_sequence_test、nv12_test 通过 ASan 和 UBSan。按重复请求命令使用 d=out/trio2/drain01，result.log 中两个 ID 各 8 帧合成数据及时间戳通过，线程及驱动均释放。未在本次临时内核上加载 Janeiro/GXP，真实硬件围栏归还仍待复测。

## 37de4ab3 HDF 驱动配流与采集

7.0.0.39、6.1.162。预览版 host、VDI 及 HCB 按上文步骤构建，两个测试分别使用 driver-agent 和 driver-capture 目录。

```sh
HWL_PREVIEW=1 HWL_DRIVER_CONFIG=1 bash tools/camera/host/run.sh "$serial" out/trio2/driver-agent
HWL_PREVIEW=1 HWL_DRIVER_CAPTURE=1 bash tools/camera/host/run.sh "$serial" out/trio2/driver-capture
```

两个 host.log 记录真实系统 HDF 驱动 Dispatch 4 打开 lcam001 和 lcam002，通过返回的设备和流对象进行 SendRequest。每路完成 640×480 NV21 配置，最大缓冲数 4。采集版每路发起 Capture(11)，收到 3 个回调、1 次 Surface 通知，NV21 内容与时间戳均正确。缓冲已归还，队列已解绑，两路均完成流释放和关闭。测试使用进程内的 HDF 驱动和合成 worker，未打开物理摄像头，尚不覆盖 CameraKit 应用链路。

## 37de4ab3 双路 Capture 回归

OHOS 7.0.0.39，6.1.162 临时内核。使用 HWL_PREVIEW=1 编译 vdi、host，带 camera_host_config.hcb，运行 `HWL_DRIVER_CAPTURE=1 HWL_PREVIEW=1 bash tools/camera/host/run.sh "$serial" out/trio2/cap07`。result.log 中 lcam001、lcam002 各一帧 640×480 合成 NV21，均为 callbacks=3、surface_events=1、returned=1、detached=1。两路关闭，worker_ok=1，CLEAN。

原厂输入的独立构建已通过，命令如下。

```sh
HWL_CP2A_DRIVER=1 HWL_BRIDGE=1 HWL_PREVIEW=1 HWL_CONFIGURE=1 HWL_COMPILER=1 HWL_NO_RECTIFACE=1 HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 HWL_GXP=1 HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 bash tools/camera/hwl.sh --check out/trio2/driver-real-local --mali
```

真实输入要求两路 HWL 各一帧，核对 HDF IPC、Surface 与 HWL 时间戳相同，并检查归还、释放和关闭。仅合成回环或仅 HWL 出帧的日志均不满足条件。A 槽成功位已清除，B 槽不可启动，尚未确认独占和启动记录恢复，因此未加载需重启清理的模块。真实完整链路、应用预览、拍照和录像待测。

## 37de4ab3 HDF 重复预览、取消和续提

`out/trio2/driver-multi-local/bridge/result.log` 记录 Pixel 7 真机的合成输入测试。系统 HDF 驱动通过 IPC 发送 Capture(repeat=true)，在快门回调中逐帧消费 640×480 NV21 Surface，核对内容、时间戳和归还。lcam001 在第 3 帧发送 CancelCapture（命令 9 返回 0），收到结束通知后用请求 12 接续 5 帧。lcam002 单次请求 11 完成 8 帧。每路各收到 8 次通知、归还 8 个缓冲，解绑、释放和关闭成功，worker_ok=1、CLEAN。

以下命令分别复测合成输入和离线构建原厂输入版本。目录须按上文准备好 CP2A 运行库、模块、HCB 和预览版 host、VDI。

```sh
d=out/trio2/driver-multi-local
HWL_PREVIEW=1 HWL_DRIVER_REPEAT=1 bash tools/camera/host/run.sh "$serial" "$d/bridge"
HWL_BURST=1 HWL_REPEAT=1 HWL_CP2A_DRIVER=1 HWL_BRIDGE=1 HWL_PREVIEW=1 HWL_CONFIGURE=1 HWL_COMPILER=1 HWL_NO_RECTIFACE=1 HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 HWL_GXP=1 HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 bash tools/camera/hwl.sh --check "$d" --mali
```

原厂版本只完成离线构建。验收要求 16 帧 HWL 请求、缓冲归还、传输、快门与 Surface 时间戳逐一吻合，排除合成数据。真实输入不从 Surface 回读像素，不保存图像。每次打开最多 8 帧，仍需验证实际传感器出帧、连续预览帧率和 CameraKit 应用链路。

## 37de4ab3 私有 Binder 双进程预览

OHOS 7.0.0.39、6.1.162，使用 gnss01 的系统库、相机 HDI 驱动和显示分配器。测试只在两个独立进程所在的私有 binderfs 中注册对象。相机宿主 UID 3028，客户端 UID 1000。先完成 GetVersion 1.0、SetCallback，再查询两路 ID、能力和设备。远端设备、流、分配器、调用方身份和回调事件次序均须匹配。

初次在私有环境中没有系统服务管理器，分配器查询 SA 5100 超时。直接返回本地分配器时，显示库注册死亡通知出现空指针，测试进程崩溃。最终通过两端交换系统 AllocatorStub 并建立 AllocatorProxy 修复，保留真实分配器及远端生命周期。这个解析入口仅编入测试探针。实际系统分配器服务的发现路径没有改动。

使用上文生成的 camera_host_config.hcb 及对应头文件，复测命令如下。

```sh
d=out/trio2/camera-ipc02
mkdir -p "$d"
cp out/trio2/camera-config01/camera_host_config.hcb "$d/"
HWL_PREVIEW=1 bash tools/camera/vdi/build.sh out/trio2/driver-ref "$d"
HWL_PREVIEW=1 HWL_DRIVER_BINDER=1 bash tools/camera/host/build.sh out/trio2/driver-ref "$d"
for n in 1 2 3; do
    HWL_PREVIEW=1 HWL_DRIVER_BINDER=1 HWL_DRIVER_REPEAT=1 bash tools/camera/host/run.sh "$serial" "$d" || break
    cp "$d/host.log" "$d/pass$n.log"
done
```

pass1.log 至 pass3.log 的宿主和客户端 PID 分别为 11798/11799、11849/11850、11898/11899。每轮 lcam001 第三帧取消并续提五帧，lcam002 连续八帧。共 48 帧 640×480 合成 NV21，回调来自 UID 3028，时间戳、内容和归还均通过。两端正常退出，私有挂载清理，原 camera_service PID 962 不变。

另见 normal/result.log。单进程预览回归使用 HWL_PREVIEW=1、HWL_BURST=1、HWL_REPEAT=1。后摄默认请求含 MUTE_OFF，前摄只带调试项，均收到八次时间戳回调，黑帧静音请求仍被拒绝。未连接物理传感器，未向全局服务发布设备，CameraKit 应用链路待测。

## 37de4ab3 原厂 HWL 与跨进程预览接入

OpenHarmony 7.0.0.39、6.1.162。原厂 CP2A 模式使用独立的 binder-cp2a-host 和 binder-cp2a-client 参数，客户端只核对时间戳、围栏、队列布局和归还，不读取帧内容。HWL 在自己的 chroot 中创建独立的 Android Binder 实例。工作进程不继承 OHOS 宿主控制通道。目录 work 为 0755，外层目录限定为 root、0700。启动器要求明确选择 cp2a-repeat，合成预览使用 pair-stage。

复用上文已核验的多帧输入目录，使用新的输出路径。下列命令仅构建检查，最后一条只做真机合成回环。

```sh
d=out/trio2/driver-ipc03
cp -R out/trio2/driver-multi-local "$d"
for part in vdi host; do
    HWL_DRIVER_BINDER=1 HWL_PREVIEW=1 bash tools/camera/$part/build.sh out/trio2/driver-ref "$d/bridge" || exit 1
done
HWL_DRIVER_BINDER=1 HWL_BURST=1 HWL_REPEAT=1 HWL_CP2A_DRIVER=1 HWL_BRIDGE=1 HWL_PREVIEW=1 HWL_CONFIGURE=1 HWL_COMPILER=1 HWL_NO_RECTIFACE=1 HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 HWL_GXP=1 HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 bash tools/camera/hwl.sh --check "$d" --mali
HWL_DRIVER_BINDER=1 HWL_DRIVER_REPEAT=1 HWL_PREVIEW=1 bash tools/camera/host/run.sh "$serial" "$d/bridge"
```

compile.log 核对 Janeiro 261 项和 GXP 295 项导入。bridge/staged.log 记录 PID 12040/12041 各自作为宿主和客户端，两个 ID 各 8 帧合成输入归还，退出码为 0，挂载恢复。check_driver.py 的 --repeat --binder 验收还要求原厂设备、会话、缓冲池、真实帧时间戳及同一批 IPC 事件。此次未加载 Janeiro/GXP，未实测原厂跨进程出帧。

## gnss01 临时 HDF 注册与 CameraKit 枚举

2026-12-26，OHOS 7.0.0.39，6.1.162，启动 37de4ab3。使用系统 libcamera_host_service_1.0.z.so 和 UID 3028，在独立挂载命名空间加载只枚举 VDI。静态表来自 CP2A，枚举前核对三个 LWIS 节点。此库不含 worker，OpenCamera 和 SetFlashlight 固定返回 -4。HDF 发布期间其他进程也能查到两个设备，退出即撤销。不要把它放入常用镜像。

- 发布前后均为 13 个 HDF 服务，CameraKit 返回 7400101，设备数为 0。
- 6 秒发布窗口内有 14 个服务。两个 ID 均返回 9 项元数据，各 213 字节。NDK 查询成功，前后摄各 1 路，均有 CAMERA_FORMAT_YUV_420_SP 640×480。
- 普通 API 23 DevProbe 冷启动 TotalTime 336 ms，日志 Camera count=2 front=1 back=1。未声明相机权限。已卸载并恢复息屏。camera_service PID 保持 962。
- 记录在 out/trio2/hdf-camera12/enum-first.log、enum-hap.log 和 enum-trial.log。这里验证了发现和能力查询，未验证硬件连续出帧、应用预览、拍照或录像。

在仓库根目录复测。需要未启用 camera_host 的 gnss01、已生成的 HCB、jan29.log 和匹配头文件。宿主的 HWL_PREVIEW 仅用于核对两种预览格式，VDI 必须单独以 HWL_ENUM_ONLY 构建。

```bash
d=out/trio2/hdf-camera12
ref=out/trio2/driver-ref
HWL_ENUM_ONLY=1 bash tools/camera/vdi/build.sh "$ref" "$d"
HWL_ENUM_ONLY=1 HWL_PREVIEW=1 bash tools/camera/host/build.sh "$ref" "$d"
cp out/trio2/camera-config01/camera_host_config.hcb "$d/"
bash tools/camera/host/run-enum.sh "$serial" "$d" check
bash tools/camera/host/run-enum.sh "$serial" "$d" trial
```

可选的应用复测按 [DevProbe](../../tools/devprobe/README.md) 检查无同名包，用 CAMERA_LIST=1 构建、签名、安装，唤醒后给 trial 命令加 CAMERA_LIST_HAP=1。脚本只启动已安装的测试包，结束后卸载本次安装并恢复屏幕状态。

## gnss01 普通 HAP 双路预览请求

2026-12-26，OHOS 7.0.0.39，6.1.162，启动 37de4ab3。普通 API 23 DevProbe 经系统相机权限对话框授权，使用 PhotoSession 和 ImageReceiver，经过系统 camera_service、HDF 驱动、VDI 到合成 worker，再由 Surface 将帧送回应用。未启用 Janeiro、GXP 或原厂 HWL，不保存像素。应用只检查尺寸、递增时间戳和数量，未验证上屏、色彩、实拍帧率或真实摄像头连续采集。

- HDC Shell 调用 CreateCameraInput 被拒，7400201，日志为 Unsupported Access Token Type。换用普通前台 HAP。ImageReceiver 使用 JPEG 接收器配置和 4 个槽位，相机预览输出显式指定 CAMERA_FORMAT_YUV_420_SP 640×480。
- 只声明 NORMAL 时打开成功，AddOutput 时 ValidateOutputProfile 找不到拍照会话的预览规格。预览版改用能力表中的 CAPTURE，框架自行补 NORMAL。V1_0 CommitStreams 仍按 NORMAL 处理。只实现预览流，没有声明 JPEG 拍摄输出。
- 允许系统默认的 CM_SRGB_FULL 及延后提供 Surface，保留单流、尺寸和格式约束。无快门的重复请求正常完成后，允许相同会话及请求号再确认一次 Stop。每次打开仍限制为 8 帧。
- 三轮均为后摄 8 帧、前摄 8 帧，各路 errors=0，共 48 帧。HAP 冷启动 TotalTime 为 308、276、330 ms。后两轮额外通过 waitpid 检查 worker 正常退出。HDF 服务数每轮 13 → 14 → 13，camera_service 保持 PID 962。应用卸载后恢复息屏。另测只枚举模式、私有 Binder 合成预览通过。
- 记录在 out/trio2/kit13 下的 ndk-denied.log、kit401.log、kit-mode0.log、kit-pass1.log 至 kit-pass3.log、enum-regression.log、binder-regression.log。正式镜像未安装测试驱动，撤销临时注册后仍无可用相机。

在上一节相同的 gnss01 设备条件下运行。先检查没有同名包，再按 [DevProbe](../../tools/devprobe/README.md) 的签名流程安装临时 HAP，构建和签名都要传 CAMERA_LIST=1 CAMERA_PREVIEW=1。首次在无摄像头的基线系统中点击 Test preview，确认仅 DevProbe 相机权限并检查 count=0。停止本次测试包再运行下列命令。kit 模式会唤醒屏幕并在前台 devprobe0 点击测试按钮，适用于 1080×2400 竖屏默认布局。复测前停止测试包以获取新 PID，结束后卸载并恢复屏幕。

```bash
d=out/trio2/kit13
ref=out/trio2/driver-ref
HWL_PREVIEW=1 HWL_KIT_SYNTH=1 bash tools/camera/vdi/build.sh "$ref" "$d"
HWL_PREVIEW=1 HWL_KIT_SYNTH=1 bash tools/camera/host/build.sh "$ref" "$d"
cp out/trio2/camera-config01/camera_host_config.hcb "$d/"
bash tools/camera/host/run-enum.sh "$serial" "$d" kit
```

## CameraKit 与 CP2A 双路工作进程

gnss01 启动 37de4ab3。专用 HWL_KIT_CP2A 构建保留 OHOS 的系统 Binder，仅由原厂工作进程创建独立 Android Binder。原厂 provider 准备完成后才发送带来源的就绪消息。宿主核对消息、驱动、两路能力和现有服务列表后短时发布。只按后摄 0、前摄 1 的顺序各开一次，每路至多 8 帧。第二次关闭后工作进程退出，宿主回收并移除服务。应用和工作进程的 16 个时间戳必须按顺序完全匹配。原厂验证还必须通过 hwl.py 的会话、缓冲区归还和硬件状态检查。

**真机验证仅覆盖合成输入。** 沿用上一节 HAP 安装方法，重新构建 Preview.ets，授予前台相机权限，测试前停止该包。kit14 在 3 次独立冷启动中各返回 16 帧，应用 PID 24044、24193、24377，启动耗时 417、325、336 ms。每张图像释放成功，匹配 48 个时间戳，三轮均回收工作进程，HDF 注册数恢复到 13。测试后卸载应用并息屏。日志 out/trio2/kit14/live1.log 到 live3.log。桥接通道的错误来源、坏包、超时测试在手机上通过，见 channel.log。

原厂路径已编译并离线校验，记录在 out/trio2/kit14/compile.log。以下只构建，使用全新目录。尚未在当前启动加载 Janeiro 或 GXP，原厂链路的应用出帧、超时和清理有待实测。上机需独占已确认可重启的工程机，测试包必须提前授权并停止。原厂模块需重启清理，禁止热卸载。

```sh
d=out/trio2/kit14/real
mkdir -p "$(dirname "$d")"
cp -R out/trio2/driver-multi-local "$d"
for part in host vdi; do
    HWL_KIT_CP2A=1 HWL_PREVIEW=1 bash tools/camera/$part/build.sh out/trio2/driver-ref "$d/bridge" || exit 1
done
HWL_KIT_CP2A=1 HWL_BURST=1 HWL_REPEAT=1 HWL_CP2A_DRIVER=1 HWL_BRIDGE=1 HWL_PREVIEW=1 HWL_CONFIGURE=1 HWL_COMPILER=1 HWL_NO_RECTIFACE=1 HWL_MAPPER=1 HWL_SESSION=1 HWL_METADATA=1 HWL_CL_SEGMENTER=1 HWL_GXP=1 HWL_JANEIRO=1 HWL_EDGE_RUNTIME=1 HWL_LOCAL_SENSOR=1 bash tools/camera/hwl.sh --check "$d" --mali
```

## 2026-12-26 普通 HAP 动态合成预览

OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。使用相同版本的 DevProbe 和已授权 CAMERA 的前台窗口，启动前先停止测试应用。沿用上节的 HCB、list、签名安装及临时注册流程。为 host 和 vdi 两次 build.sh 均传入 HWL_KIT_DISPLAY=1 HWL_KIT_SYNTH=1 HWL_PREVIEW=1，运行
`HWL_KIT_DISPLAY=1 bash tools/camera/host/run-enum.sh "$serial" out/trio2/display16 kit`。
只有合成源可用此模式。启动参数 --ps probe kitDisplay 不能与 -W 混用。未使用实际摄像头，窗口仅在内存采样。

四轮各两路，每路生成 8 帧 640×480 图案。普通 CameraKit PreviewOutput 输出到 XComponent，首帧停留约 800 ms，第 1 和第 8 帧窗口各 16 个点均匹配，结束标志从 0 变为 1，后摄方向编码 6，前摄 7。仅证明这两个时点的图案更新，不计为连续帧率或真实成像。日志见 out/trio2/display16/live{1,2,3}.log 和 trial4.log。

显示版 probe 拒绝普通 kit-trial，返回 2，未注册。使用配套的非显示版合成程序和同一 HAP 重测 ImageReceiver，两路各 8 个时间戳匹配，见 out/trio2/receiver16/run.log。测试后已撤销注册、卸载应用并熄屏，camera_service PID 962 未变。

## 2026-12-26 不截屏的预览与原厂工作进程

OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。按 kit14 安装新版前台 HAP，使用普通合成 worker，设置 HWL_KIT_LIVE=1 运行 run-enum.sh 的 kit 模式。该模式通过 --ps probe kitLive 启动 XComponent，仅接受按顺序到达的一次 frameStart 和一次 frameEnd，既不采样窗口也不保存图像。out/trio2/live18/run1.log 中 PID 27825 两路均为 began=1 ended=1，释放错误为零。receiver.log 逐一匹配 16 帧合成时间戳，markers.log 复测合成图案成功。回调本身不能证明窗口图像内容。

原厂路径在上述 kit14 构建命令中对 hwl.sh 额外设置 HWL_KIT_LIVE=1。保留 --check 只构建，结果见 out/trio2/live18/compile.log。必须配套更新 hwl 和 hwl-allocator.so。切镜头等待受同一个 22 秒截止时间约束。Kit 模式下两路各需交付 8 帧，提前关闭返回 89，会话销毁后仍有未完成帧或迟到错误时拒绝通过。真实运行仍需核对原厂帧、缓冲区归还、传输、前台回调及注册清理，未在本次启动加载相机模块。

`bash tools/camera/bridge/test-device.sh "$serial" out/trio2/live18/transport` 返回 CHANNEL_OK 和 WORKER_OK。在手机本地套接字测试信号中断、超时、异常命令、提前关闭和完整双路状态，不打开传感器。

## 2026-12-26 应用主动停止连续预览

OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。在 kit14 的 host 和 vdi 构建及 run-enum.sh kit 命令上同时增加 HWL_KIT_STREAM=1，不启用 DISPLAY 或 LIVE。使用新版 CAMERA_PREVIEW 测试包。此模式把采集上限和缓冲池容量分开，每路最多 120 帧，缓冲池仍最多 8 个。验收要求应用实际收到至少 24 帧、主动停止、未触及上限、两路逐帧时间戳匹配、释放全部图像并结束会话。

首次 out/trio2/stream19/run.log 中，前摄停止时释放了 24 帧，但生产端已在交付第 25 帧，接收器提前释放，报错一次。现在等 frameEnd 以及已收图像全部释放后再关闭，要求稳定 6 次，每次间隔 10 ms，最多检查 150 次。out/trio2/stream20/run.log、run2.log、run3.log 的普通 HAP 均在第 24 帧主动停止，两路各收到并释放 25 帧。三轮合计 150 帧合成数据，时间戳全部匹配，camera_service PID 962 未变，卸载后回到桌面并保持亮屏。

原厂模式在 kit14 原厂三个构建命令同时增加 HWL_KIT_STREAM=1。必须配套重建 host、VDI、hwl 和分配器，见 out/trio2/stream19/compile.log。当时只完成 --check 和离线测试，后续实测见下节。

## 2026-12-26 原厂前后摄连续送帧

wake-pair23，OpenHarmony 7.0.0.39，内核 6.1.162，启动 989748ac。沿用 stream19 的原厂构建与运行参数，使用临时注册的 HDF 驱动，普通前台 DevProbe 通过 CameraKit ImageReceiver 接收 640×480 YUV。只处理内存帧，不保存照片或视频。证据目录为本机 out/trio2/stream19/real。

- run23.log 和 hwl23.log 中后摄交付 20 帧，第 21 帧已有快门时间戳和输出，两个缓冲区均归还，Flush 返回 0，但回调错误标志已置位，未进前摄。旧日志没有首个异常回调类型，不能断言具体错误码。
- 连续模式现读取 ACAMERA_REQUEST_PARTIAL_RESULT_COUNT。两颗摄像头都报告 2。每帧最多等待 2500 ms 收齐快门时间戳、输出及末批元数据，再 Flush 并等预取缓冲归还。缺末批、回调错误、释放不全或时间戳不匹配均不能通过。固定八帧接口保持原样。
- run24.log 和 hwl24.log 中 HAP PID 4499 从后摄切到前摄，分别在释放第 24 帧时主动停止，最终各释放 25 帧，errors=0、completed=2。每帧 issued=2、returned_mask=3，KIT_TIMESTAMPS_OK source=cp2a。原厂工作进程回收，临时服务注销，24 个 LWIS 节点空闲，固件路径恢复。
- run25.log 和 hwl25.log 中 HAP PID 5579 再次完成后摄和前摄各 25 帧，逐帧时间戳匹配，零错误，两轮合计 100 帧。确认服务注销、节点空闲及固件路径恢复后卸载 DevProbe。

该测试仅覆盖短时真实图像传输。每帧仍单独 Flush，尚未验证连续实时帧率、真实 XComponent 上屏、拍照、录像或开机常驻。

## 2026-12-26 原厂前后摄接入 XComponent

wake-pair23，启动 191efb74。按 live18 构建并签名 CAMERA_LIST=1 CAMERA_PREVIEW=1 的 DevProbe，确认权限弹窗只涉及相机。原厂八帧模式也使用末批元数据等待，验收增加 --kit 检查。执行 kit14 原厂命令时增加 HWL_KIT_LIVE=1，不启用 DISPLAY、STREAM 或合成源。第二次先停止应用，再用同一启动 ID 设置 HWL_REUSE_BOOT。

out/trio2/live18/real 的 run26.log、hwl26.log 和 run27.log、hwl27.log 均通过 KIT_SURFACE_CALLBACKS_OK source=cp2a。两个前台进程 3189 和 3637 各完成后摄到前摄切换。两轮共 32 帧 640×480 YUV，双方各 8 帧每轮，返回掩码与发放数匹配。两路每次均为 began=1 ended=1、errors=0，completed=2。回收工作进程、注销服务、24 个 LWIS 节点空闲并恢复固件路径。卸载后正常重启至 e040a64d，临时驱动消失，桌面重新获焦，见 reboot27.log 和 desktop27.log。

此处只证明真实帧传输和预览开始、结束回调。未读取窗口像素、未截屏，未验证画面方向、颜色或每帧实际呈现。仍需常驻驱动和应用长时间预览。
