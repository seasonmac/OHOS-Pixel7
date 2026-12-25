# Pixel 7 Vulkan 图形管线与提交节奏

2026-12-25，panther optical02，OpenHarmony 7.0.0.39，内核 6.1.162，启动 81ef725f。普通 DevProbe 调试 HAP，SDK 23，未增加应用权限。初版 120 帧探测与下列 480 帧对照分开，不混入统计。

## 真机结果

三次独立进程均在 Mali-G710 使用 XComponent、VK_OHOS_surface、FIFO 及 4 张 RGBA8 UNORM 交换链图像。每次绘制 480 帧，每帧使用顶点与片段着色器绘制全屏三角形，按画面位置生成四色区，中心标志按段内帧号从黑变白。每帧执行 acquire、draw、submit、present 和 fence 等待。应用区域为 1080×2292，系统截图为 1080×2400。三次完成后的截图各核对四个色区及白色中心，5 个 16×16 像素块逐通道误差均不超过 12。

| 记录 | 系统 VSync 周期 ms | 渲染线程开始到首次 present 返回 ms | 完成后进程 RSS KiB |
|---|---:|---:|---:|
| a1 | 16.62360 | 85.438 | 236656 |
| a2 | 16.60925 | 65.160 | 235864 |
| a3 | 16.58725 | 83.404 | 236448 |

每轮在同一交换链按 A、B、B、A 顺序各绘制 120 帧。A 直接提交，B 每帧先请求 OH_NativeVSync 回调。时间取 vkQueuePresentKHR 成功返回后的单调时钟。每段只统计内部 119 个间隔，P95 使用向上取整的第 95 百分位。单位为毫秒。

| 方式 | 间隔数 | 中位数 | P95 | 最大 | 小于 5 ms | 超过 25 ms | 超过 50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 714 | 7.824 | 16.000 | 20.742 | 300 | 0% | 0% |
| B | 714 | 16.614 | 19.319 | 23.715 | 0 | 0% | 0% |

VSync 减少密集提交，P95 增加 3.319 ms。A 的返回速度超过屏幕刷新速度，不能据此认定每次提交都显示在面板上。RS 在第一轮唤醒后仍报告 90 Hz，回调周期对应约 60 Hz。没有变更系统调度策略。时间不含应用拉起到渲染线程开始的开销，尚未测物理首帧和实际呈现丢帧。RSS 为进程快照，未分离两种策略的内存。

a3 完成后息屏再唤醒，锁屏窗口获焦。重新启动同一 Ability，PID 与窗口 ID 保持不变，确认焦点后 wake/frame.jpeg 再次通过五区检查。仅证明最终画面保留，未验证绘制中交换链重建。查看当时内核环形日志未发现 Mali/GPU fault、reset 或 hang。卸载测试包后计数为 0，恢复息屏，亮度 179，自动关闭。

## 复测

在仓库根目录执行。默认不打包原生库。需要 GLSLC 指向可用的 glslc，或预先设置 SHADER_DIR 为含 vert.inc 和 frag.inc 的绝对路径。本机 NDK 30 的 glslc 报 dyld missing symbol，本次使用服务器已有 NDK r23，在 Linux 用以下命令生成两个文件并取回 Mac。

```sh
for t in vert frag; do
  glslc -fshader-stage="$t" -mfmt=c - -o - < "tools/graphics/present/quad.$t" > "$t.inc"
done
```

```bash
WITH_VULKAN=1 bash tools/devprobe/build.sh
# 按 tools/devprobe/README.md 对本次输出签名，确认无同名包后安装
for run in a1 a2 a3; do
  bash tools/graphics/present/capture.sh "$serial" "out/p2-present/$run"
done
python3 tools/graphics/present/check.py out/p2-present/{a1,a2,a3}
```

使用新的输出目录。每轮会停止本次安装的 DevProbe，唤醒并以参数 `--ps probe present` 启动，仅在测试窗口获焦时取图。实测在 a1 与 a2 之间另做一次息屏唤醒。结束后卸载本次安装的包。日志和截图仅保存在本地 out/p2-present，各轮为 render.log、frame.jpeg，单元测试见 tests.log。

## fence01 绘制中切换和息屏

2026-12-25，panther，OpenHarmony 7.0.0.39，内核 6.1.162，启动 bde5e630。DevProbe 在启动约两秒、已提交第 121 帧后离开前台。前后台组按 Home 后等两秒重新拉起。息屏组执行 suspend，等两秒 wakeup，再等一秒明确拉起同一 Ability。此前仅唤醒的一次试验未重新获焦，因此不把此组计为自动恢复或深度休眠验证。

### 从日志到画面

初版在 Present.ets 用 onPageHide 和 onPageShow 切换条件渲染，移除后重建 XComponent。两轮同一进程均有旧线程 released、新交换链及 480 次提交，但截图中心为黑色，未显示预期末帧。无中断对照通过。改成不同组件 ID 后仍失败一次，渲染树同时出现 vkSurface0Surface 和 vkSurface1Surface。没有足够证据把原因归到系统合成器。

本次保留 XComponent，注册原生 SurfaceHide 和 SurfaceShow 回调，隐藏时停止并回收渲染线程，显示时在同一组件上重新创建 Vulkan 资源。只修改开发测试应用。校验程序检查进程号、线程释放日志、新交换链、480 帧时间序列和焦点内截图的五个像素块。中心白色只能证明采样时符合末帧图案，不能证明中间每帧都实际显示。

### 复测

沿用上文编译签名方法。安装后在仓库根目录执行以下命令，结束后卸载本次测试包。原始记录位于 out/p2-resume，r1、r2 为条件渲染，s1 为不中断对照，b/r1 为不同 ID，w1 为仅唤醒。c 目录为保留组件的版本。

```bash
out=out/p2-resume/c
mkdir -p "$out"
for n in 1 2 3; do
    bash tools/graphics/present/capture.sh "$serial" "$out/r$n" resume
    bash tools/graphics/present/capture.sh "$serial" "$out/w$n" wake
done
python3 tools/graphics/present/check.py --resume "$out"/r{1,2,3}
python3 tools/graphics/present/check.py --resume "$out"/w{1,2,3}
```

### 数据

| 路径 | 末帧检查 | 显示回调至首次提交返回 ms | RSS KiB | FIFO / 加 VSync 提交间隔 P95 ms | 超过 25 ms 次数 |
|---|---|---|---|---|---|
| 条件渲染，Home | 0/2 | 98、91 | 239220–239780 | 12.537 / 19.635 | 0 / 0 |
| 保留组件，Home | 3/3 | 71、51、70 | 238760–238880 | 15.047 / 18.787 | 1 / 0 |
| 保留组件，息屏后显式拉起 | 3/3 | 52、73、35 | 238564–238884 | 17.493 / 19.797 | 1 / 3 |

每种提交策略在条件渲染组有 476 个间隔，另两组各 714 个。最长 40.789 ms。条件渲染计时起点为页面显示，保留组件为原生 Surface 显示，日志精度为毫秒。两种回调层级不同，且旧方案画面不正确，不能据此声称提速。各轮完成后的 RSS 为快照。六轮均在原进程重建后提交 480 帧，采样时像素通过。收尾 dmesg 筛选未见本轮 GPU reset，测试包已卸载并息屏。未重启复测。

## fence01 交换链格式

2026-12-25，panther，OpenHarmony 7.0.0.39，6.1.162，启动 bde5e630。libpanther_icd.so 的 SHA-256 为 ff3a4ea88b6b2e2fa7a759dc53cf91330ef3fe8c23441a6684bda94ba4f44761。沿用上文同一套着色器和采样位置。只请求 VK_COLOR_SPACE_SRGB_NONLINEAR_KHR，检查创建时采用的确切格式，不回退到其他格式。

| VkFormat | 绘制与截图 | 首次提交返回 ms | FIFO / 加 VSync 间隔 P95 ms | RSS KiB |
|---|---|---:|---:|---:|
| 37 R8G8B8A8_UNORM | 480 帧，五个色块通过 | 58.395 | 20.092 / 18.492 | 237908 |
| 43 R8G8B8A8_SRGB | 480 帧，五个色块通过 | 76.216 | 14.897 / 18.844 | 236388 |
| 43 切换恢复 | 同进程重建后 480 帧，五个色块通过 | 75.196 | 12.283 / 19.247 | 238684 |
| 4 R5G6B5_UNORM_PACK16 | 创建交换链失败 | — | — | — |
| 64 A2B10G10R10_UNORM_PACK32 | 两次创建交换链均失败 | — | — | — |

首次提交返回从渲染线程开始计时。每组每种策略仅 238 个间隔，不据此比较格式优劣。色块为纯色，不能验证 sRGB 中间灰阶传递曲线。枚举还包含 HDR10 ST2084 和 HLG，未验证 HDR 上屏。

### 失败定位

4 和 64 都出现在 surface 的可选格式中，但 vkCreateSwapchainKHR 返回 -1000000000。VulkanSwapchainLayer 的 GetSwapchainGrallocUsageOHOS 返回 -11，与 [ICD 的 usage 白名单](../../performance/panther/native-vk/vkloader/native.h)一致。独立使用 OH_NativeBuffer_Alloc、1080×2292、usage 0x308 测试两轮，RGBA_8888 的 pitch 为 4352，释放返回 0。两轮 RGB_565 和 RGBA_1010102 均分配失败。GbmAllocMem 拒绝了原生格式 3 和 34。下一步需同时检查分配器格式映射、按字节对齐、ICD 对不同像素大小的导入检查及合成层通道顺序。未放宽现有校验。

### 复测

先按上文安装本次 WITH_VULKAN=1 的调试包。在仓库根目录执行，每轮使用新目录。以下命令保留失败结果并继续验证其他格式。原始记录在 out/p2-formats，含 f37、f43、r43、f4、f64、re64、allocator.log、buffers.log、alloc-repeat.log 和 tests.log。现场已卸载测试包，恢复息屏。

```bash
out=out/p2-formats
mkdir -p "$out"
for fmt in 37 43 4 64; do
    if bash tools/graphics/present/capture.sh "$serial" "$out/f$fmt" steady "$fmt"; then
        python3 tools/graphics/present/check.py --format "$fmt" "$out/f$fmt"
    else
        echo "capture failed for $fmt"
    fi
done
bash tools/graphics/present/capture.sh "$serial" "$out/r43" resume 43
python3 tools/graphics/present/check.py --resume --format 43 "$out/r43"
# 任一原生格式分配、行跨度检查或释放失败时返回非零
bash tools/graphics/present/buffers.sh "$serial"
```

## fence01 线性缓冲区候选

2026-12-25，启动 bde5e630，OpenHarmony 7.0.0.39，6.1.162，Mali-G710。未改动手机分区和服务。上文普通 HAP 的格式 4 和 64 仍无法创建交换链。

### 真机隔离验证

在仓库根目录运行以下命令。使用新目录，脚本会编译原版和候选 ICD，核对原版与真机库摘要，再将静态包含候选导入代码的临时测试程序传到手机。测试结束后删除手机上的程序。

```bash
mkdir -p out/p2-linear
bash performance/panther/native-vk/vkloader/linear.sh "$serial" out/p2-linear/check1
```

[测试程序](../../performance/panther/native-vk/vkloader/linear.c) 使用与设备分配器相同的 DRM CREATE_DUMB 和 PRIME 导出接口。只申请自身的缓冲区，不设置显示模式或扫描输出。根据每像素字节数把存储宽度对齐至 1088，保留可见尺寸 1080×2292。经候选 ICD 的 usage 和 image 路径导入，调用 vkCmdClearColorImage，等待队列完成并使用 DMA_BUF_IOCTL_SYNC 后按行回读。此处验证清屏写入与存储，未运行片段着色器、OHOS 交换链、窗口合成或 HDR 输出。

| VkFormat | 原生格式 | 每行字节 | 分配字节 | 三轮回读 |
|---|---|---:|---:|---|
| 37 | RGBA_8888 | 4352 | 9977856 | 9 帧，零差异 |
| 4 | RGB_565 | 2176 | 4988928 | 9 帧，零差异 |
| 64 | RGBA_1010102 | 4352 | 9977856 | 12 帧，零差异 |

每轮分别写入红、绿、蓝，格式 64 还写入 R=1、G=513、B=1022、A=2，期望值 0xbfe80401。共检查 74,260,800 个可见像素。过短行跨度、尺寸不足、受保护缓冲区及两种新增格式的错误原生格式均被拒绝。日志在 out/p2-linear/check1/test.log。未见 GPU reset，结束时 render_service PID 1017、wlan0 up、SLEEP。

### 产物与边界

- [ICD](../../performance/panther/native-vk/vkloader/native.h) 需要显式定义 PANTHER_EXTENDED_LINEAR。未定义时生成的原版库与真机一致。候选 SHA-256 为 a25e1d3c79dd19986b4bdd5c13357786ab3a2482f92b94de870bd5af58e40e57。
- [分配器构建脚本](../../ports/phone/allocator/linear.sh) 在服务器 out/panther 下执行，使用同目录的模板和两份补丁。先验证原始源码并应用现有补丁，再给候选应用 [linear.patch](../../ports/phone/allocator/linear.patch)。保留原始 p0-core02/allocator 源路径生成对照，核对动态导出和对照库。服务器目录 linear.HnYbXDZB，原版 SHA-256 为 89272d5ec77e40efe7787843cdd6677db9abc07004253dce5e1ef65d057db3aa，与真机完全相同。候选为 0193c23ebdbf3c972fd0519a0d3fab214232b80377444c8f20af3f3dc8ee2022。原版和候选都保留了既有的有符号与无符号比较编译告警。
- 本节记录时仅在服务器编译，后续已完成[独立进程联合验证](#bus01-分配器与候选-icd-联合验证)。下一步需在系统中联合部署两个候选，重复 buffers.sh、格式 4 和 64 交换链实测、截图颜色和唤醒检查，复测现有 RGBA8 与视频路径。默认构建尚未启用候选。

## bus01 扫描输出与交换链深度

2026-12-25，Pixel 7，OHOS 7.0.0.39，6.1.162，启动 6ad134d8。DevProbe 的 1080×2292 RGBA8 FIFO 全屏绘制，Mali-G710。每次新进程执行 480 帧，按直接提交、等待 VSync、等待 VSync、直接提交各 120 帧。四张图像为默认值，三张为本机驱动允许的最小数量。两组各三轮，面板报告 90 档，NativeVSync 周期 16.599 至 16.627 ms。

可选 SCAN_IDS=1 在同一 render pass 末尾写入带固定位的帧号和其反码。手机端只对测试窗口读取 DRM plane 48 的 20 个指定点，不导出原始像素。先读活动 FB，再同步 DMA-BUF，核对采样前后 FB 未变，仅输出解码编号、单调时钟、采样间隙、读耗时和帧完成计数。采样可受调度、驱动锁和读取本身影响。统计每段最后 80 次提交，避开启动动画，不跨段计算间隔。每组每种方式共 480 个候选编号，P95 用向上取整法。帧完成计数取六个区间各自末次减首次后求和，允许计数和读图时点不同步。

| 图像数与提交方式 | 读到的编号 | 帧完成增量 | 编号更新间隔 P95 ms | 超过 25 ms | 提交返回到观察编号中位 / P95 ms |
|---|---:|---:|---:|---:|---:|
| 4 直接 | 239/480 | 236 | 19.370 | 3/233，1.29% | 65.982 / 83.272 |
| 3 直接 | 479/480 | 474 | 19.799 | 2/473，0.42% | 67.132 / 92.631 |
| 4 VSync | 472/480 | 473 | 19.882 | 8/466，1.72% | 53.518 / 85.654 |
| 3 VSync | 475/480 | 477 | 20.471 | 6/469，1.28% | 65.738 / 70.696 |

三图像限制了提交速度。直接提交每段全部 119 个间隔合并后，中位值由 7.067 增至 16.558 ms，小于 5 ms 的间隔从 311/714 降至 7/714。实际编号更新间隔中位值分别为 16.666、16.600 ms。观察到更多编号主要因为相同帧数用了更长的时间，未提升屏幕刷新率。未观察到的编号也可能由采样遗漏，不能据此逐个判定物理丢帧。延迟只计 present 返回到读到该编号的时间，无法代表触控到发光时间。直接提交的延迟 P95 变差，保留默认四图像，提供三图像选项用于应用调优。

四图像与三图像组的进程结束绘制后 RSS 中位值分别为 237076 和 236812 KiB，渲染线程开始至首次提交返回中位值为 62.967 和 57.370 ms。两组先后运行，样本少，未单独核算显存。

三图像关闭编号后各做一次前后台和息屏恢复，启动三秒并确认第 121 帧后打断。显式重新拉起后验证同进程旧 Surface 释放、新 Surface 重建、完整 480 帧及五区截图。show 至首次提交返回分别 41 和 46 ms。未验证自动回前台。收尾时内核环形日志中 Mali/GPU 后跟 fault、hang、reset 或 timeout 的匹配数为零，已卸载测试包，设备息屏，wlan0 up。尚未做长时间负载验证。

复测沿用本文的 SHADER_DIR、签名与安装步骤，每次使用新的记录目录，确认设备息屏、未安装同名用户应用。每次更换配置前卸载上轮临时包。下列 paths 均相对仓库根目录，日志保留在 out/p2-scan。a 为未记录帧完成计数的预试，b、c 未采集到完整数据，三轮均排除。正式采集逐次打开计数节点读取，避免依赖偏移读取支持。

```bash
d=out/p2-scan
mkdir -p "$d"
WITH_VULKAN=1 SCAN_IDS=1 MIN_IMAGES=0 bash tools/devprobe/build.sh
# 签装上述包后
for run in d e f; do bash tools/graphics/present/scan.sh "$serial" "$d/$run"; done
python3 tools/graphics/present/scan.py 4 "$d"/{d,e,f}
WITH_VULKAN=1 SCAN_IDS=1 MIN_IMAGES=1 bash tools/devprobe/build.sh
# 签装上述包后
for run in m1 m2 m3; do bash tools/graphics/present/scan.sh "$serial" "$d/$run"; done
python3 tools/graphics/present/scan.py 3 "$d"/{m1,m2,m3}
WITH_VULKAN=1 SCAN_IDS=0 MIN_IMAGES=1 bash tools/devprobe/build.sh
# 签装无编号包后
for mode in resume wake; do
  bash tools/graphics/present/capture.sh "$serial" "$d/$mode" "$mode" 37 3
  python3 tools/graphics/present/check.py --images 3 --resume "$d/$mode"
done
```

## bus01 线性缓冲区片段着色器验证

2026-12-25，Pixel 7 bus01，OpenHarmony 7.0.0.39，内核 6.1.162，启动 6ad134d8，Mali-G710。两组独立构建，每组三次启动测试进程。沿用上文的私有 DMA-BUF 和候选 ICD 导入路径，不更换系统库。原有清屏后增加一次全屏三角形绘制。片段着色器分别将 x、y、x 与 y 按位异或、x 与 y 之和按通道位宽取低位并归一化。CPU 按目标格式独立打包预期值，等待队列完成并同步 DMA-BUF 后逐行比对 1080×2292 个像素，跳过行尾填充。

| 格式 | 每行字节 | 渐变帧 | 可见像素比对数 | 差异 |
|---|---:|---:|---:|---:|
| RGBA8 | 4352 | 6 | 14,852,160 | 0 |
| RGB565 | 2176 | 6 | 14,852,160 | 0 |
| A2B10G10R10 | 4352 | 6 | 14,852,160 | 0 |

10 位颜色各通道覆盖 0–1023，透明度覆盖 0–3。两组日志相同，另以默认配置单独复测 30 帧清屏通过。收尾内核环形日志中 Mali/GPU 后跟 reset、hang、timeout、fault 的匹配为零，临时目录计数为零，设备息屏、wlan0 up。不能据此认定 OHOS 分配器、交换链、合成、面板 10 位显示或 HDR 通过。格式 4 和 64 的系统交换链失败项仍保留。

### 复测与构建

使用可正常运行的 spirv-as 和 spirv-val 时，设置 SPIRV_TOOLS 为其目录并省略下面构建主机工具及导出 SPIRV_AS_VALIDATE 的两行。本机 NDK 30 预编译工具在处理完整输入时出现 dyld missing symbol，改用随 NDK 安装的 SPIRV-Tools 源码，离线构建只做汇编和 Vulkan 1.0 校验的辅助程序。缺少 OpMemoryModel 的反例返回 1，未生成着色器。

```bash
p=performance/panther/native-vk/vkloader
d=out/p2-gradient-repeat
mkdir "$d"
bash "$p/build_spirv_host.sh" "$d/clean"
export SPIRV_AS_VALIDATE="$d/clean/host"
DRAW_GRADIENT=1 bash "$p/linear.sh" "$serial" "$d/run"
bash "$p/linear.sh" "$serial" "$d/clear"
```

本机记录为 out/p2-gradient 下的 run1/test.log、run2/test.log、clear/test.log、end.log 和 tests.log。run2 用仓库脚本从新目录构建主机工具。两组手机测试程序 SHA-256 均为 942dca909ab3441c6a1b33393ca2520b07cbb05426c51628065e79100d01d81c。测试程序直接编入候选 ICD 代码，另行编译的候选库哈希仍为上文的 a25e1d3c 开头的值。

## bus01 分配器与候选 ICD 联合验证

2026-12-25，Pixel 7 bus01，OpenHarmony 7.0.0.39，内核 6.1.162，启动 6ad134d8，Mali-G710。直接调用原版和候选版 libdisplay_buffer_vendor.z.so 的 GbmAllocMem 与 GbmFreeMem，分别在独立进程加载。两组共六对进程，均编入同一候选 ICD。分别用 1080、1087、1088、1089、1080 的宽度依次申请三种格式，高度 2292，usage 0x308。每次以返回的 DMA-BUF 导入 Vulkan，清屏、绘制上节渐变、同步并逐像素检查。释放后用 F_GETFD 检查原描述符已关闭。未替换或挂载库。

| 格式 | 原版成功分配 | 候选成功分配 | 宽度不超过 1088 时行跨度 B | 宽度 1089 时行跨度 B |
|---|---:|---:|---:|---:|
| RGBA8 | 30/30 | 30/30 | 4352 | 4416 |
| RGB565 | 0/30 | 30/30 | 2176 | 2240 |
| RGBA_1010102 | 0/30 | 30/30 | 4352 | 4416 |

原版拒绝新增格式均返回 -2 和空句柄。120 次成功分配均通过清屏、渐变和释放检查。两组日志一致，合计 298,363,392 个渐变像素零差异。分配长度向上对齐至 4096 字节。原有直接 DRM 分配的清屏和渐变测试各重跑一组通过。收尾 render_service 仍为 PID 987，内核环形日志的 GPU 异常筛选为零，临时目录计数为零，wlan0 up，设备息屏。系统分配器及 ICD 哈希不变。

**接口差异**。设备端 drivers/peripheral/base/buffer_handle.h 的句柄长 56 字节，候选分配指令也为 56 字节。本机 API 23 native_window/buffer_handle.h 在 virAddr 后另有 key。初版直接按 SDK 大小复制造成越界读取，try1、try2 作废。测试现按设备布局读取并逐字段转换，保留原始句柄用于释放。此差异只在测试中确认。候选 ICD 导入使用两者共有的前缀。应用实际使用的 OH_NativeBuffer、系统交换链、合成及 HDR 输出仍需联合部署验收，不能沿用此处结果。

### 复测

使用上文 SHA-256 为 0193c23e 开头的服务器候选，设置 allocator 为本地文件路径，沿用上节 SPIRV_AS_VALIDATE 或 SPIRV_TOOLS。脚本同时核对手机原库完整哈希。只对上述两个版本的 VDI 私有接口有效。

```bash
p=performance/panther/native-vk/vkloader
d=out/p2-alloc-repeat
mkdir "$d"
for run in edge1 edge2; do
    bash "$p/gbm_probe.sh" "$serial" "$allocator" "$d/$run" || break
    python3 "$p/gbm_check.py" "$d/$run/test.log"
done
```

本机记录在 out/p2-alloc，正式样本为 edge1/test.log 和 edge2/test.log，fixed1 为单一宽度预试。clear、draw 为直接 DRM 回归，end.log 为清理与哈希检查，tests.log 为主机测试。正式测试程序 SHA-256 为 29c99b2a0dcdf3b699b3dc4d53f3729d424bd456a840ed2f31dd90299d2cbac3。离线检查另行注入像素错误、异常句柄、非零保留项、错误行跨度、进程失败、缺失释放、启动变化，七项均被拒绝。

## linear01 离线图形镜像

2026-12-25，基于现机 bus01，只更新系统 Vulkan ICD 与 vendor 分配器，未合入 HEVC 候选。构建树 foundation/graphic/graphic_2d/frameworks/vulkan_layers/swapchain_layer/swapchain_layer.cpp 第 521–524 行将格式 4 和 64 分别映射至 RGB_565 和 RGBA_1010102，和上节实际验证的接口一致。枚举的 HDR 色彩空间仍需单独验证。

修复 P0 首次添加 libpanther_icd.so 的规则在增量构建中被复用导致的文件已存在错误。仅首次装入 P0 清单时使用 NEW，后续镜像对照原库哈希再替换。两份输入必须同时通过完整哈希校验。构建检查逻辑分区、内核与驱动、文件系统、目标库哈希、属主 0:0、模式 0644 和原 SELinux 标签，并校验 sparse super 的逻辑分区内容。

```bash
export PATH="/usr/local/opt/e2fsprogs/sbin:/usr/local/opt/e2fsprogs/bin:$PATH"
python3 scripts/linear_incremental.py out/p1-peripherals/bus01 out/p1-rs/stock/lp.bin \
    out/p1-kernel/link02 out/p2-gradient/run2/candidate.so out/p2-alloc/candidate.so out/p2-alloc/linear01
(cd out/p2-alloc/linear01 && LC_ALL=C shasum -a 256 -c SHA256SUMS)
```

使用新输出目录。六份镜像独立校验通过。debugfs 再次提取两库与候选逐一匹配，libfcodec.z.so 仍是 bbd61bf5 开头的原库。init_boot 和两个 dlkm 镜像与 bus01 相同。记录在 out/p2-alloc/linear01/linear.json、SHA256SUMS，device_tested=false。本节只验证离线产物。启动、HDC、格式 4 和 64 的窗口合成、唤醒与重启仍未测。

| 文件 | SHA-256 |
|---|---|
| system.img | ffbeaf24f62cd5e2d64a984ce10f04d229a2a8716fbf4449f6d717392b67f78b |
| vendor.img | 617b946c799f26ef3637559888b2c98875ee073d3be07b52ac39c53b8d8b243d |
| super.img | f7c097317784f2a6dc7d2aec0d1f989463c26df69b53c9b88c4711b8419634ee |
