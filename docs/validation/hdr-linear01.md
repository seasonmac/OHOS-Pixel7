# Pixel 7 Vulkan HDR 验证

当前 [hdr01 真机结果](#同机普通-hap-对照) 与 [重启复测](#普通重启复测) 均确认缓冲区元数据可读，面板仍为 8 bpc。下文先记录修复前的 linear01。

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39，内核 6.1.162，启动 0203e741，Mali-G710。**HDR 未通过**。本轮未更改系统库。沿用 [linear01](vulkan-present.md#linear01-真机交换链与灰阶) 的 10 位 A2B10G10R10 交换链，四图像，1080×2292。普通 HAP 的 SHA-256 为 05fedb3a14826fbccaf8f0ab3e549b8e79332235120f33e1925cafae52e544fb。

## 结果

SDR、BT.2020 PQ 和 BT.2020 HLG 各做一次正常启动和一次息屏唤醒后显式拉回。后者在第 121 帧后中断，核对 AWAKE → SLEEP → AWAKE、同一进程释放和重建 Surface。六组均完成 480 帧，截图能分辨五档灰阶。以下为每组 VSync 两段共 238 个提交返回间隔，不能代表物理呈现帧时间。

| 模式 | Vulkan 色彩空间 | 窗口读回 | 正常启动 P95 ms / 超过 25 ms | 唤醒后 P95 ms / 超过 25 ms | 唤醒后 show 至首次提交返回 ms |
|---|---:|---:|---:|---:|---:|
| SDR | 0 | 25 | 31.093 / 25 | 33.863 / 47 | 82 |
| PQ | 1000104008 | 31 | 33.019 / 29 | 35.634 / 49 | 72 |
| HLG | 1000104010 | 30 | 32.841 / 33 | 35.039 / 46 | 67 |

- display.hdrFormats 和 colorSpaces 均为空。Vulkan 提供 swapchain_colorspace 和 hdr_metadata 扩展。PQ、HLG 均调用 vkSetHdrMetadataEXT，该接口无返回值。窗口创建后和第 480 帧后的色彩空间读回均匹配别名。
- OH_NativeWindow_GetLastFlushedBufferV2 回读末帧，原生格式 34。六组的颜色空间、HDR 类型和静态元数据查询全返回 50002000，底层日志为 40602000（GSERROR_NO_ENTRY）。没有证据证明元数据到达合成端。
- 三种模式写入相同的归一化码值 0.08、0.18、0.30、0.44、0.58，并用变化的小方块驱动刷新。聚焦时每个灰块中央取 16×16 个像素，系统 JPEG 截图的 RGB 中位数均为 20、46、77、112、148。DRM 状态仅见 RX24，活动 bpc 为 8。截图本身无法测量面板亮度或证明色调映射正确。

## 定位与修复边界

1. 设备与构建树 p0-core02/buffer_vdi 的 libdisplay_buffer_vdi_impl.z.so 哈希同为 bccd832e0ef261ca9e7f835ef8eba8a18caa1d0a37137ae4199ccef119da6393。应用映射此库，METADATA_SRV 的 RegisterBuffer 第 123 行报错。ports/phone/build_components.py 使用 device/qemu/common/virt_full/hardware/display/src/display_gralloc/display_buffer_vdi_impl.cpp，RegisterBuffer、SetMetadata、GetMetadata、ListMetadataKeys、EraseMetadataKey 直接返回 DISPLAY_NOT_SUPPORT。下一步需要支持跨进程共享缓冲区的元数据注册、读写和释放，验证生产者写入和消费者读回，再核对合成、色调映射与面板能力。单进程缓存无法满足要求。
2. 设备与构建树 libvulkan_swapchain.so 同为 793b8046e43936238493458287fc533cf2e76a748380310bd91f2c38d0115ffc。native_window.cpp 反向查表可返回 DISPLAY 别名，HDI 2.4 的 CM_BT2020_HLG_FULL 和 CM_DISPLAY_BT2020_HLG 值相同。实测 HLG 返回 30，原 SetMetaData 仅判断 4，会走 HDR10 分支。这条源码路径可确定，但元数据读取已失败，无法声称真机缓冲区已写入 HDR10。
3. [0078 补丁](../../patches/0078-vulkan-hlg-alias.patch) 已注册进 patches/series。针对 SHA-256 为 36d4900a63d26a95acad6a28a19c2fc5eff8c61a9c6c86528e953b03a4bff1ae 的 swapchain_layer.cpp 无模糊应用，使用产品 Ninja 头文件及库、SDK 23 交叉编译原版与候选，18 个动态导出一致。主机测试执行补丁分支，4 和 30 均选择 HLG，5 和 31 均选择 HDR10。本机交叉编译对照与服务器正式产物哈希不同，未将库部署到手机。该补丁不实现 VDI 或面板 HDR。

## 复测

沿用 [Vulkan HAP 构建和签名](vulkan-present.md) 的两份着色器。开始时确认设备无同名应用，使用新目录，结束后卸载本次安装包并恢复息屏。

```bash
export WITH_VULKAN=1 HDR_PROBE=1 SHADER_DIR="$PWD/out/p2-present"
d=out/p2-hdr-repeat
mkdir "$d"
bash tools/devprobe/build.sh >"$d/build.log" 2>&1
bash tools/devprobe/sdk-sign.sh "$(tail -1 "$d/build.log")" >"$d/sign.log" 2>&1
hdc -t "$serial" install "$(tail -1 "$d/sign.log")"
for mode in steady wake; do
    for s in sdr pq hlg; do
        bash tools/graphics/present/capture.sh "$serial" "$d/$mode-$s" "$mode" 64 4 "$s"
    done
done
hdc -t "$serial" shell 'aa force-stop org.panther.devprobe; power-shell suspend'
hdc -t "$serial" uninstall org.panther.devprobe
python3 tools/graphics/present/hdr_check.py "$d"
```

本机 out/p2-hdr/buffer 下各组 render.log、drm.log、frame.jpeg，另有 hlg-errors.log、live.log、end.log。out/p2-hdr/summary.log 为检查结果，当前预期非零退出。第一版测试程序三次在 vkEnumerateDeviceExtensionProperties 附近崩溃，见 out/p2-hdr/crash.log。移除约 65 KiB 固定栈数组，按扩展数在堆上分配后，窗口预试和六组正式测试均未再出现该崩溃。收尾时测试包已卸载，RenderService 981 保持，HDC 和 Wi-Fi 在线，手机息屏。

## 10 位缓冲区元数据隔离验证

2026-12-25，仍为上述 linear01，启动 0203e741。补查产品源码发现，0031 在 panther 上直接读写每个 SurfaceBufferImpl 的 metaDataCache_，不会进入 VDI 的元数据方法。WriteToMessageParcel 传递的是句柄与原始几何信息，新对象缺少原来的缓存。原版隔离对照能复现 HAP 的底层错误码。是否足以解释 HAP 的全部失败，仍需整机验证。

[0079](../../patches/0079-panther-hdr-metadata.patch) 在 0031 后应用。只为 panther 新分配、无预留项的 RGBA_1010102 句柄追加一个带版本标记的 memfd。沿用已有的句柄序列化与释放路径。共享页固定 4096 字节，按键单独发布，键 1–4 每项最多 248 字节，键 5 最多 3064 字节。超长写入返回错误，旧值不变。空值和删除分开表示。共享键绕过旧的写缓存，防止另一对象删除后，原对象重写相同值被错误跳过。其他键和未标记句柄仍用本地缓存。

| 真机测试 | 对照 | 候选 |
|---|---|---|
| 同进程两个 SurfaceBufferImpl，经系统 MessageParcel 序列化再读取，三轮 | 格式 12 和 34 均为 0/0 个预留项，读键 3 返回 40602000 | 格式 12 不变。格式 34 为 1 FD 和 1 整数，五键全部匹配。双向删除、同值重写、混合列表和释放原对象后读取均通过 |
| 两进程真实 GBM 分配，分配前 fork，经 SCM_RIGHTS 发送 DMA-BUF 和共享页，三轮 | 未跑原版 | 1080×2292 格式 34，五键上限写入、越界拒绝、反向删除与空值、禁止截断、错误标记拒绝、释放后两个 FD 关闭均通过 |

第一项使用产品头文件、SDK 23 和真机动态库，直接将原版或修改后的 SurfaceBufferImpl 编入独立程序。第二项直接测试补丁中的共享页和真实 GBM，未经过 Binder。两项均用测试字节验证传递，未验证 HDR 载荷语义。未安装系统库，未重启服务。尚未测 Binder 跨进程完整链路、并发高负载、应用沙箱、合成和面板。每次访问需要映射和解除映射，需实测开销。写入中进程死亡可能使该键不可用，读取会有限重试后报错。普通 HAP 六组原始失败结果不变。

复测时在仓库根目录执行。第一个源码目录为 linear01 的 OHOS 树或其 surface_static.ninja 及 surface_buffer_impl.cpp 编译依赖快照，第二个为相同产品的预编译 libc++ 头和 out/panther/packages/phone/system/lib64 运行库根所在的 OHOS 树。输出目录须为新目录。

```bash
bash tools/graphics/present/metadata_ipc.sh "$serial" out/hdr-ipc-repeat
python3 tools/graphics/present/metadata_parcel.py "$serial" out/p2-meta/vendor-src out/p2-fcodec/ohos out/hdr-parcel-repeat
```

证据在本机 out/p2-meta/run1/test.log、out/p2-meta/repro/parcel.log。复测程序 SHA-256 对照 1a881855a828642bfe6220811becff4c199591573b1667a5e9c196acf589e059，候选 6ba3af696df6dd27c574d4409a8e8a03b6f2cdf59e609ae64fb4cdf39ff20db2。

## hdr01 产品库与 Vulkan 队列验证

2026-12-25，Pixel 7，linear01 启动 0203e741。**候选库通过进程内 Vulkan 回归，整机 HDR 尚未验收**。本轮用产品编译器、原 Ninja 参数和独立输出目录重编两个改动单元。为保留 [相机退出修复](fence.md)，Surface 链接时仍将 INVALID_FENCE 标为 PROTECTED。对照 SHA-256 和真机系统库完全相同。候选与对照的动态导出名称和类别分别为 817 项和 18 项，逐项一致，候选无 INVALID_FENCE 动态重定位。

| 库 | linear01 对照 SHA-256 | hdr01 SHA-256 |
|---|---|---|
| libsurface.z.so | edf40c1cf8d77d03cb867f55e8faa2e2a90ab99c967966d2ab6953cddbbdba8d | efc7d7fc22026e4de449e9aed024db11e903806cac6e608a8514b6a0be33793a |
| libvulkan_swapchain.so | 793b8046e43936238493458287fc533cf2e76a748380310bd91f2c38d0115ffc | ff7a3a594958d3ed722607e10e097bfcb96ac4737ee20e5ffdd36ae79c8d2d44 |

### 真机结果

仅对独立进程设置 LD_LIBRARY_PATH，dladdr 和进程映射核对实际加载路径。使用 OH_ConsumerSurface_Create 和 NativeImage 消费端，先测试直接写入，再复用普通 HAP 的 present.c、着色器和 HDR 图案。Mali 10 位交换链每次提交后等待队列空闲，消费端读取颜色空间、类型与 48 字节静态元数据，再用 OH_NativeBuffer_WriteToParcel 和 ReadFromParcel 重建对象并再次核对。每种色彩空间每轮 32 帧，原版与候选交替三轮。下表仅统计最终一次完整运行 queue2。

| 观察项 | 原版 | 候选 |
|---|---|---|
| PQ 消费端 | 96/96，空间 31，HDR10 | 96/96，空间 31，HDR10 |
| HLG 消费端 | 96/96 错标为 HDR10，空间 30 | 96/96，空间 30，HLG |
| 重建对象后颜色、类型及静态载荷全部匹配 | 0/192，三项读取均为 50002000 | 192/192，含 48 字节逐字节比对 |

原版 HLG 误标已在真实 Vulkan 提交时复现。另跑五轮相机退出，10 次 fence 检查均看到独立且已初始化的两份对象，五次释放均为 0，camera_service 983 和 render_service 981 保持。相机列表仍为空。队列在单进程内消费，不经过 RenderService 上屏，逐帧等待空闲也不用于衡量性能。

### 复测与镜像

服务器 linear01 构建树 out/panther 下执行。将仓库 ports/phone/hdr/build.py、patches/0078-vulkan-hlg-alias.patch 和 patches/0079-panther-hdr-metadata.patch 放在同一暂存目录，用 python3 调用该脚本。只使用最后输出 verified 的目录。从 candidate/libsurface/ 与 candidate/libvulkan_swapchain/ 分别取同名共享库，放到本机 out/p2-meta/hdr01。原始源码不修改。当前服务器构建目录为 hdr.2yuoeygz。构建日志在本机 out/p2-meta/build2.log。

```bash
bash tools/camera/build.sh
SHADER_DIR="$PWD/out/p2-present" bash tools/graphics/present/metadata_queue.sh "$serial" out/p2-meta/hdr01 out/p2-meta/queue-repeat
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 scripts/hdr_incremental.py out/p2-alloc/linear01 out/p1-rs/stock/lp.bin out/p1-kernel/link02 out/p2-meta/hdr01 out/p2-meta/images-repeat
```

正式证据在 out/p2-meta/queue2/{queue.log,fence.log} 和 q2.log。离线输出 out/p2-meta/images/hdr.json 仅含 /system/lib64/chipset-sdk-sp/libsurface.z.so 和 /system/lib64/libvulkan_swapchain.so，device_tested=false。候选与 linear01 的 SHA256SUMS 各六项复核通过，vendor、两份 dlkm 和 init_boot 未变。候选 super.img 为 71264656f431f78c5831bda9747f50a7d5871fba554f26aee9ba2b770e62c1d9，system.img 为 b390f7c01e713b6604fe2b3ed19efc5cb2972660db6e77581e916b1221bf1e8b。

## hdr01 刷写与回读

2026-12-25。刷前 A 槽启动成功，panther，非 userspace，已解锁，电量 100%，super 为 0x1fc800000。核对 linear01 的 system_a、vendor_a、init_boot_a、boot_a、vbmeta_a、LP 和两份 dlkm。临时加载已校验的 pixel-reboot.ko，通过 HDC 进入 bootloader，保持 A 槽，仅写 super，七段成功，49.413 秒。回退镜像为 out/p2-alloc/linear01/super.img。未擦除 userdata。

首启 9c5c9393，内核 6.1.162，启动完成。HDC、桌面与 Wi-Fi 在线，system_a 和 vendor_a 整分区回读哈希各自匹配。RenderService 977。RGBA8、RGB565、RGBA_1010102 申请与释放通过，跨度分别为 4352、2176、4352。五轮实装相机退出正常，仍枚举零台。原始日志见 out/p2-meta/{preflash,fastboot,flash,firstboot,readback,native,camera}.log。

新版普通 HAP SHA-256 为 3865bba4e5e51adf61950647bd052b0b1328b5ae3a15594939c2c69b225ce3cd。HDR 成功条件增加 SMPTE 2086 与 CTA-861 静态元数据共 48 字节全部匹配。linear01 常规及唤醒共六组读回均为 50002000。第一次唤醒尝试未等到第 121 帧即中止，见 linear/pre-wake-sdr。脚本改为有时限地等待第 121 帧和最终完成日志，同时核对 PID，排除已完成才中断的样本。以下首帧从 render 函数计时到首次提交返回，RSS 为录制结束时的进程驻留集。时延仅比较同机单轮，不能据此断言性能变化有统计显著性。

### 同机普通 HAP 对照

两边均以相同的签名包完成 6 × 480 帧。每项左侧为 linear01，右侧为 hdr01。长帧列为两个 VSync 段共 238 个间隔中超过 25 ms 的次数。使用上面的 hdr_check.py，原始目录为 out/p2-meta/{linear,installed}，汇总在同名 .log。旧版退出非零，候选通过。

| 场景 | 提交间隔 P95 ms | 长帧数 / 238 | 渲染首帧 ms | RSS KiB | 唤醒后 show 至首帧 ms |
|---|---:|---:|---:|---:|---:|
| SDR | 32.253 → 18.527 | 26 → 0 | 74.538 → 54.881 | 233904 → 230744 | — |
| PQ | 32.948 → 32.536 | 36 → 33 | 76.080 → 71.421 | 231060 → 231472 | — |
| HLG | 34.189 → 31.021 | 42 → 28 | 66.892 → 62.900 | 231540 → 231344 | — |
| 唤醒 SDR | 33.704 → 31.959 | 41 → 21 | 78.125 → 54.568 | 234052 → 234056 | 79 → 55 |
| 唤醒 PQ | 33.030 → 32.001 | 36 → 20 | 96.916 → 89.421 | 233392 → 233928 | 98 → 90 |
| 唤醒 HLG | 33.032 → 33.509 | 41 → 42 | 57.823 → 111.605 | 234296 → 234052 | 59 → 113 |

hdr01 的六组末帧均读回正确颜色空间 25、31、30，PQ 和 HLG 的四组类型分别为 1 和 0，48 字节静态载荷全部匹配。SDR 未设置 HDR 标签。HLG 唤醒后首帧变慢，需重复采样。六组五档码值仍为 20、46、77、112、148，DRM RX24、8 bpc，显示能力列表仍为空。**缓冲区元数据修复通过，面板 HDR 未通过**。

### 桌面与重启

首轮桌面测试的内核事件时间戳存在多个前导空格，采集器未匹配，序列检查拒绝结果。修复过滤脚本并增加早期开机时间戳及敏感载荷过滤测试，原有 TE 连续性校验保持。按 [桌面复测步骤](launcher-bus01.md) 再测 18 次，见 out/p2-meta/launcher2/summary.json。亮度 2521，Launcher 1777 与 RenderService 977 全程保持。设置最终恢复为 90，设备息屏。标称 90 Hz 时实际 TE 仍约 60.2 Hz，未通过高刷新验收。

| 请求模式 | 实测 TE Hz | 硬件完成间隔 P95 ms | 最长 ms | 超过 1.5 个周期 |
|---|---:|---:|---:|---:|
| a90 | 60.22 | 16.826 | 33.208 | 1/244（0.41%） |
| b60 | 60.23 | 16.797 | 33.373 | 7/238（2.94%） |
| c90 | 60.22 | 16.821 | 49.724 | 5/240（2.08%） |

### 普通重启复测

启动 e9782723，A 槽，HDC 1071、RenderService 1038、Launcher 1800、wlan0 up，两份实装库 SHA-256 不变。用同一签名包重新安装并重复六组，均完成 480 帧，末帧色彩空间 6/6 正确，四组 PQ 或 HLG 类型与 48 字节载荷全部匹配，SDR 不带 HDR 标签。见 out/p2-meta/secondboot.log、restart/ 与 restart.log。首启和重启两次测试合计 5760 个完成提交的帧，元数据仅在每组最后一帧读取。

| 场景 | 提交间隔 P95 ms | 长帧数 / 238 | 渲染首帧 ms | RSS KiB | 唤醒后 show 至首帧 ms |
|---|---:|---:|---:|---:|---:|
| SDR | 19.179 | 3 | 64.363 | 231532 | — |
| PQ | 18.857 | 1 | 47.734 | 231968 | — |
| HLG | 18.953 | 1 | 40.770 | 231492 | — |
| 唤醒 SDR | 33.680 | 30 | 77.087 | 234388 | 77 |
| 唤醒 PQ | 33.106 | 43 | 72.449 | 234160 | 73 |
| 唤醒 HLG | 34.804 | 41 | 81.197 | 234084 | 81 |

重启后三组常规启动共 5/714 个间隔超过 25 ms，唤醒后三组为 114/714。唤醒 HLG 的 show 到首帧从上轮 113 ms 变为 81 ms。常规组固定先运行，尚不能分离唤醒、运行顺序、温度和负载影响。后续应交错采样，记录 GPU 频率、温度与提交阶段耗时。

重启后按 [AVC 复测步骤](video-mfc.md#复测步骤) 运行与 linear01 相同的静音 1080p 测试包，SHA-256 为 8826edffe4be4a015510b567ffd814b10e5f935d7ffb60ff052d48e1c0381b18。服务 928 持有 /dev/video6，MFC 显示 H264，前六次采样 21.27 秒内中断增加 638。七张截图色块阶段为 0、1、2、3、4、5、2，含 Home 后同一进程恢复，应用 RSS 194416–195476 KiB。停止三秒后无硬件实例，设备句柄释放。静音片源不能验收音画同步。见 out/p2-meta/avc、avc.stats、avc-release.log。

两次启动在收尾点核对，RenderService 和桌面 PID 各自不变，筛查未见 GPU reset 或本轮新增的原生与 JS 崩溃文件。测试包已卸载，刷新设置为 90，HDC、Wi-Fi 在线，手机息屏。见 out/p2-meta/before-reboot.log、end.log。当前系统保留 hdr01。
