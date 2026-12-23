# Panther 原生图形栈

适用于 OpenHarmony 7.0、Panther、6.1.162 真机验证基线。此目录只包含源码、增量构建脚本和验证工具。厂商驱动需要从对应设备提取，不能使用任意版本的 Mali 库。

## 数据流

RSUniRenderThread 获取屏幕帧，通过已有的 OHOS Raster 帧对象拿到已同步的 SurfaceBuffer。Bind 校验格式、尺寸、步长及保护标志，在同一线程调用 Ganesh Vulkan，导入线性 DMA-BUF。屏幕画布绑定 SkSurface 后沿原有 RS 节点树绘制。Ganesh 提交后在同一个 Vulkan 队列追加完成栅栏，导出 SYNC_FD。通过 OHOS FlushBuffer 向显示端传递 SyncFence，同时交给 BufferManagerGuard 合并到输入缓冲区的释放栅栏。完成交接后调用 RSRenderFrame::Reset 避免重复刷新。资源在 Ganesh 释放渲染目标时销毁。没有窗口包名选择、SKP 串行化、进程间传输或 Android 渲染进程。

主屏从 OHOS 合成配置获取请求宽高，校验逻辑尺寸、实际分配尺寸、行跨度和容量。Panther 为 1080 × 2400 RGBA8888，使用 4352 字节行距时仅绘制前 1080 像素。受保护缓冲区不会走 CPU 映射或本实现的 Vulkan 导入。HDR、非 RGBA8888 屏幕、超出范围或无法导入时保留已有路径。普通 RGBA/BGRA 图层由 Ganesh 导入同一 DMA-BUF 作为纹理，不能导入时保留位图上传。普通 SDR 非同步截图直接在离屏 DMA-BUF 绘制，完成信号同时用于保护源纹理和通知后台线程。后台线程按目标行距复制到调用方要求的 PixelMap。同步请求、显式 DMA 输出请求、冻结窗口、HDR 或无有效上下文仍使用原路径。线性 NV12 和 NV21 经生产者栅栏等待后将同一个 DMA-BUF 按 R8 和 RG8 导入两个 Vulkan 图像，色度平面偏移为行跨度乘以高度，使用 Ganesh 的 TextureFromYUVATextures，沿用原有全范围 BT.601 处理，其他色域、压缩布局及硬件保护内容需要另行验证。仅在直接导入失败时通过 SkYUVAPixmaps 上传平面。该优化只针对合成阶段，不涉及视频解码器内部复制。

## 系统入口

- 系统 libvulkan.so 从 /system/etc/vulkan/icd.d/panther.json 发现 libpanther_icd.so，经适配后的 Mali HAL 建立设备。Ganesh 使用同一系统加载器。OHOS 交换链层通过 VK_OHOS_native_buffer 接入线性 DMA-BUF，获取图像时导入同步 FD，呈现时向队列提交等待信号量的操作，按图像复用可导出的 Vulkan 栅栏，将 SYNC_FD 交给 OHOS。导出失败时等待该栅栏完成，未创建栅栏时退回队列等待。
- 系统 libEGL.so 的 Panther 构建将 EGL 和 GLES 入口交给 libpanther_egl.so，GL 入口由它依赖的 Mali 库提供。普通线性 RGBA8888 窗口直接通过 Mali EGL 窗口表面绘制，驱动在绘制开始时从 OHNativeWindow 取得缓冲区和获取栅栏。发布时将驱动返回的同步文件直接传递给 OHOS。egl/window_abi.h 使用单个数据文件描述符和实际行距、容量、尺寸作为本地句柄，按 AIMapper v5 编码元数据，未启动 Android 图形服务。可供 CPU 读取的队列在再次绘制前同步缓存。受保护窗口仍拒绝导入。分配器对非保护的 GPU 读写或 HW_COMPOSER 用途的 RGBA、BGRA、RGBX、BGRX 8888 缓冲区按 16 像素对齐存储宽度，保留逻辑宽度。非保护的偶数尺寸 NV12 和 NV21 按 64 字节对齐行跨度。尺寸切换时按旧逻辑尺寸绘制，在交换时用一次 GPU blit 缩放到新缓冲区，下一帧使用新尺寸。若在绘制前发生尺寸变化，使用 OH_NativeBuffer_Alloc 获取临时旧尺寸缓冲区。其他可导入的 RGBX、BGRA、BGRX 格式仍保留 Pbuffer 路径。
- 设备节点权限是 graphics:shader_cache 0660，覆盖使用该组的应用。SELinux 保持真机原来的 Permissive。切勿在其他产品上直接复用这项权限决定。appspawn 预加载的 Mesa 库可能保留映射，判断实际后端应结合设备描述符、上下文返回值和像素测试。

## 增量构建

在 Mac 上设置 REMOTE、OUT、SDK、MALI、CXX_SO 和 PANTHER_ETC，运行 bash build.sh。OUT 指向构建机相对家目录的隔离 OHOS out/panther，SDK 指向 OpenHarmony SDK 23 的 native 目录，MALI 为设备 /vendor/panther/libGLES_mali.so 的私有副本，CXX_SO 为设备 /system/lib64/chipset-sdk-sp/libc++.so 的副本。PANTHER_ETC 指向部署前的 system/etc，必须包含原始 ueventd.config 和 init/graphic.cfg。脚本制作含 12 个文件的 rootfs 增量目录，不写手机。制作镜像时仍需保留目标文件的属主、权限和 SELinux 标签。

构建也可分开执行。先用 REMOTE 和 OUT 运行 bash build_sources.sh，只上传明确列出的图形源文件和构建脚本，核对下载哈希。取最后一行输出作为 OBJECTS，再设置 SDK、MALI、CXX_SO、PANTHER_ETC 执行 bash package_local.sh。后者全程离线，在 Mac 上适配 Mali、链接 Ganesh、构建 ICD、EGL 和测试程序并生成增量目录。SHA256SUMS 校验本次打包内部一致性，另须对照 tested.sha256 判断是否与手机逐字节匹配。

Skia 从 m133 的 GPU 对象和 VMA 增量链接，verify.py 核对既有导出及动态依赖。RS 要求 codex-r143、diag162.nwMJnjUR、diag162.uStQBC69 和 diag162.b59qfQQo 等历史增量目录及原始链接输入。rs/build.py 检查源码及旧库哈希。该流程依赖现有构建产物，尚不能从一个空输出目录全量重建。tested.sha256 记录真机部署文件，编译目录等差异可能改变重新链接的文件哈希。

## 复核

- 获取 hidumper -s RenderService -a "gles" 的两次输出，观察 Panther RSUniRender 行。计数为进程启动后的累计值。submitted 统计成功提交，fenced 统计导出实际栅栏的主屏帧，syncSubmit 统计同步路径或无须文件描述符的提交，presentFailed 统计带栅栏刷新失败，fallback 记录未绑定的屏幕帧，lost 记录提交时上下文失效，videoImports 和 videoUploads 分别统计直接导入和回退上传。yuvTextures、dmaTextures 和 bitmapUploads 分别统计 YUV 纹理、DMA-BUF 纹理和位图上传分支。gpuCaptures、captureFallback 和 captureFailed 统计普通截屏路径的成功、回退及读回失败。GLES 诊断上下文单列，应显示 ARM 和 Mali-G710。
- 检查 render_service 的 /proc 映射、/dev/mali0 文件描述符、内核异常、故障日志和实际显示输出。单独打开设备文件不能证明每帧在 GPU 执行。
- 在画面静止时开始和停止 graphic 类别的 hitrace。运行 python3 verify.py trace 和 python3 trace_stats.py trace。前者比对屏幕刷新、成功导入和提交次数，后者统计耗时。跨越采样边界的帧可能造成计数差异。
- 回滚时按部署批次还原备份和标签，先还原服务和系统加载器，再撤下新增驱动。不要只替换一部分互相依赖的库。
- 使用 vkloader 子目录生成的 wsisystem，经系统 Vulkan 交换链向 ImageReceiver 提交 32 帧并逐像素读回。使用 egl 子目录的 window full 和 window full es2 测试窗口、损伤区域交换、EGLImage 和读回。egl/webgl.c 仅在设备回环接口提供一次性测试页面，浏览器访问 http://127.0.0.1:18391/start 后执行顶点和片段着色器测试。
- verify_system.py 输入为设备文件 sha256sum、设备权限、上述窗口测试、wsisystem 及 hidumper 输出的拼接。它仅检查这些证据，无法代替实屏读回和应用场景验证。

- verify_runtime.py 接收本轮测试目录，读取 launch、launch.trace、cardcheck、check、play 和 end。要求冷启动主屏刷新与提交数一致，启动纹理全部按 4352 字节行距导入，截图和视频纹理计数增长，播放进度增加至少 10 秒。该检查专用于当前测试流程和分辨率。

## 呈现同步测试

在 Mac 设置 SDK 和 MALI_OHOS（已适配的驱动路径），运行 bash test_fences.sh。将输出的 3 个文件放在设备上同一专用测试目录，避免与系统库混用。在该目录运行以下命令，生成的 3 份日志取回后执行 python3 verify_fences.py vkfence es2 es3。探针仅用于测试，禁止将带 TRACE_FENCE 的库打包到系统。

```sh
chmod 755 direct window
(./direct; echo rc=$?) >vkfence 2>&1
(LD_LIBRARY_PATH="$PWD" ./window full es2; echo rc=$?) >es2 2>&1
(LD_LIBRARY_PATH="$PWD" ./window full; echo rc=$?) >es3 2>&1
```

Vulkan 探针用直接驱动加载扩展，系统入口需另用 wsisystem 复测。逐帧核对像素后才等待命令缓冲区复用，防止呈现后主动等待队列掩盖消费者过早读取。SYNC_FD 的 -1 可以表示已完成，但此项探针特意要求每帧得到实际文件描述符。

## 尺寸及视频验证

- resize full 和 resize full es2 在同一窗口交替请求 1080×2400 和 2400×1080，检查 EGL 句柄、尺寸、实际缓冲区和逐像素颜色。切换时按新窗口大小缩放提交前一幅内容，下一帧使用新尺寸。
- probe 宽 高 校验 Ganesh 在两个 DMA-BUF 间绘制和采样。video_probe 宽 高 使用交替的 NV12、NV21 红蓝棋盘，按中心色度采样和全范围 BT.601 独立计算每个像素的 RGB 值，允许各通道误差不超过 4。
- verify_video.py 接受测试目录和播放中的 hidumper 文件。要求 systemtests 中包含两种 EGL 窗口、五种 Ganesh 尺寸和四种 YUV 尺寸的独立验证，以及启动后视频上传回退为零。verify_runtime.py 另查播放时长、屏幕和截图计数。

## 主屏同步复核

- 使用 async_probe 交替填充 3 个不同的 DMA-BUF，每批先提交 3 帧，再等待各自完成信号并读回，共 96 帧。pending 指提交后立即检查尚未完成的栅栏数。
- 在测试机桌面上用 sh 执行 trace_display.sh，传入 /data/local/tmp 下不存在的输出文件路径，保存标准输出为 after.stats。脚本创建独立的 tracefs 实例，进行三次桌面往返，退出时删除实例。对采集的内核跟踪运行 python3 verify_waits.py 跟踪文件 RenderService进程号 composer_host进程号。按 GPU 时间线、上下文和序号匹配每次等待开始、完成信号及等待结束。开始时可能已经完成，不能把等待调用次数当作阻塞次数。
- verify_async.py 接收测试目录和完整的 hitrace 文件列表，核对屏幕刷新、绑定、队列提交、带栅栏交接、显示计数及错误。trace_stats.py 的 gpu 是 CPU 端调用跨度，不等于 GPU 实际执行时长。

## 最近任务截图

- 在 RSUniRenderThread 通过 SurfaceBuffer 分配 RGBA8888 目标，保留原截图的色彩空间。Ganesh 导入失败时保留同步 GPU 读回。沿用原有窗口遍历、隐私处理、缩放、旋转和回调。
- GPU 提交后通过 RSBackgroundThread 等待完成栅栏，按 DMA_BUF_IOCTL_SYNC 的 READ 范围读取，源行尾填充不进入 PixelMap。此路径保留一次 CPU 复制，后台任务不访问 Ganesh 上下文。同步失败时返回空结果，禁止读取未完成帧。
- 最多缓存一个已完成读回、容量不超过 4 MiB 的普通缓冲区。仅在宽高匹配时取走复用。每次重新创建 GPU 包装，绘制前清为透明。失败、超时或尚在读取的缓冲区不返回缓存。
- asyncCaptures 计入 gpuCaptures。verify_capture.py 依次接收带累计计数的输出和若干完整 hitrace，检查渲染与后台任务属于同一进程的不同线程。只对本应走异步路径的用例执行该检查。trace_stats.py 分别统计 capture、allocation、capture_submit、completion、fence_wait、readback。completion 包含等待和复制，不能与它们直接相加，且可能与渲染线程重叠。

## 范围

厂商二进制版本由适配脚本锁定。设备端验证覆盖线性 RGBA 主屏、NV12/NV21 代码路径中的实际播放格式、窗口绘制、WebGL 和 Vulkan 交换链。未证明所有 HDR、DRM 保护视频、外接显示器、系统级旋转、其他 GPU 或长时间老化。主屏常规路径使用 GrSyncCpu::kNo。提前退出、接口缺失和导出失败时保留同步保护。主屏请求可复用缓冲区时仍沿用原有等待，EGL 获取缓冲区仍使用 poll。

- 运行 python3 trace_queue.py 文件.trace 统计同进程同线程 SetFrameIsRender:1 到 RequestFrame 的间隔。最后一列标记最长间隔开始前 200 ms 至结束时同进程是否有 SetPowerStatus。该区间包括其他绘制准备工作，不能直接当作缓冲区等待时间。

### 主屏关屏与显示提交

rs/build.py 在 RSScreen 的同步 HDI 关屏调用前后维护主屏关屏计数。只有主屏、非镜像、活动区域未变化且原有电源渲染控制允许时才进入已有的 RENDER_SKIP_IF_SCREEN_OFF 分支。正常屏幕缓冲区等待和电源状态发布顺序保持原样。trace_stats.py 的 screen_wait 覆盖 WaitUntilScreenNodeBufferReleased 整个调用，unavailable 表示返回 false。

在解锁的测试机上，使用 sh trace_power.sh /data/local/tmp/新目录 运行三轮 OHbili、灭屏、唤醒和桌面往返。需要 OHbili 和内核跟踪权限，运行前确保没有其他 hitrace 会话。将 drm.trace、drm.raw 取回本机，再运行 python3 trace_power.py drm.trace drm.raw。原始跟踪包含系统调用参数，留在本地。两个跟踪需使用同一 boot 时钟。脚本仅配对 composer_host 的 arm64 ioctl，按命令码识别 DRM 连接器属性和原子提交。交叉核对 DRM 文件描述符和电源事件数量，缺少属性调用的样本不能用于对照。max_wait_ms 和 max_commit_ms 取与电源调用重叠的完整跨度，0 表示未见重叠或低于显示精度。deferred 统计进入主屏关屏跳帧路径的次数。


### EGL 直接入队验收

将 egl/build.sh 产出的 window、resize、late 和 egl/test_windows.sh 分别放入同一台测试机的同一目录，在该目录执行 sh test_windows.sh，不设置 LD_LIBRARY_PATH。保存输出后运行 python3 verify_window.py 报告文件。测试在 GLES 3 与 GLES 2 下分别验证稳定窗口、绘制前改尺寸、绘制后改尺寸。每组 32 帧均校验上下两半方向、交替颜色、全部像素、EGLImage 自建帧缓冲区、稳定表面句柄以及行距。预期每组稳定窗口 32 次直接带栅栏入队、0 次拷贝，两类尺寸切换每组 24 次直接带栅栏入队和 8 次切换拷贝。计数器按进程累计，测试程序使用进程内增量。仅有探针结果不足以证明应用通过，另需浏览器冷启动和 WebGL 回读。

接口参考 [AOSP NativeWindow](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/libs/nativewindow/include/system/window.h) 和 [AIMapper](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/graphics/mapper/stable-c/include/android/hardware/graphics/mapper/IMapper.h)。仅适配当前固定版本 Mali 驱动调用的窗口和只读元数据接口。

额外运行 stresswin full，检查 320 帧、直接带栅栏入队和文件描述符趋势。使用 python3 verify_browser_start.py WebGL回调文件 同轮hilog文件 核对普通应用的首帧交换与着色器输出，回调文件旁需保留同名 .maps 进程记录。
